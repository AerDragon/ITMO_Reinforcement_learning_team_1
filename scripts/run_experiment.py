#!/usr/bin/env python3
"""Run the configurable MBPP mutation experiment on a manifest of any size.

Sandboxed commands (need Linux with bubblewrap): reference, main, all.
Control commands (stdlib only, any OS): summarize, check.
The executor itself lives in scripts/pilot.py and is reused unchanged.
"""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import io
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import time
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "configs" / "main.json"

MANIFEST_FIELDS = [
    "mutation_id",
    "sample_index",
    "task_id",
    "group",
    "mutation_type",
    "code_path",
    "counterexample_path",
    "change_note",
    "counterexample_note",
]
MAIN_TYPES = {"boundary_shift", "operator_replacement", "edge_case_omission"}
CONTROL_TYPE = "hardcode"

# Statuses produced by the candidate itself versus by the infrastructure.
CANDIDATE_STATUSES = {"pass", "assertion_failed", "runtime_error", "timeout"}
INFRA_STATUS = "sandbox_error"
STATUS_FIELDS = [
    "reference_stock_status",
    "mutant_stock_status",
    "reference_counterexample_status",
    "mutant_counterexample_status",
]
ROW_STATUSES = ["ok", "invalid_counterexample", "infra_error"]
ROW_STATUS_FIELDS = ["mutant_stock_status", "reference_counterexample_status", "mutant_counterexample_status"]

RUN_FIELDS = [
    "mutation_id",
    "sample_index",
    "task_id",
    "group",
    "mutation_type",
    *STATUS_FIELDS,
    "stock_tests_passed",
    "counterexample_proves_wrong",
    "mutant_counterexample_failure",
    "status",
    "mutant_stock_seconds",
    "total_seconds",
    "attempts",
]
EXTRA_FIELDS = ["reference_extra_status", "mutant_extra_status", "extended_tests_passed"]
REFERENCE_FIELDS = [
    "task_id",
    "solution_kind",
    "status",
    "stock_tests_passed",
    "seconds",
    "attempts",
]
PROPERTY_FIELDS = [
    "sample_index",
    "task_id",
    "answer_type",
    "answer_category",
    "edge_test_count",
    "has_edge_test",
]
OUTPUT_KEYS = ["main_runs", "task_properties", "reference_runs", "metadata", "summary"]


class ExperimentError(RuntimeError):
    """Raised when inputs or results violate the experiment contract."""


@dataclass(frozen=True)
class TimedRun:
    status: str
    seconds: float
    attempts: int


def _pilot():
    """Import the sandbox executor lazily: control commands must not need it."""
    try:
        from scripts import pilot
    except ModuleNotFoundError:
        import pilot  # type: ignore[no-redef]
    return pilot


def _prepare_data():
    try:
        from scripts import prepare_data
    except ModuleNotFoundError:
        import prepare_data  # type: ignore[no-redef]
    return prepare_data


# --------------------------------------------------------------------------- IO


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def write_csv(path: Path, rows: Iterable[Mapping[str, Any]], fields: Sequence[str]) -> None:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(output.getvalue(), encoding="utf-8")


def write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path)


def file_sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ----------------------------------------------------------------------- config


def load_config(path: Path, output_dir: Path | None = None) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    missing = [key for key in ("name", "manifest", "outputs", "limits") if key not in config]
    missing += [f"outputs.{key}" for key in OUTPUT_KEYS if key not in config.get("outputs", {})]
    if missing:
        raise ExperimentError(f"Config {path} lacks keys: {', '.join(missing)}")
    config["config_path"] = str(path)
    config["config_sha256"] = file_sha256(path)
    config["manifest_path"] = PROJECT_ROOT / config["manifest"]
    outputs = {}
    for key in OUTPUT_KEYS:
        target = PROJECT_ROOT / config["outputs"][key]
        outputs[key] = (output_dir / target.name) if output_dir is not None else target
    config["output_paths"] = outputs
    extra = config.get("extra_tests_dir")
    config["extra_tests_path"] = PROJECT_ROOT / extra if extra else None
    config.setdefault("infra_retries", 2)
    config.setdefault("expected", {})
    return config


def apply_limits(config: Mapping[str, Any]) -> None:
    """Push config limits into the pilot executor, which reads module globals."""
    pilot = _pilot()
    limits = config["limits"]
    pilot.TIMEOUT_SECONDS = float(limits["timeout_seconds"])
    pilot.CPU_SECONDS = int(limits["cpu_seconds"])
    pilot.MEMORY_BYTES = int(limits["memory_bytes"])
    pilot.OUTPUT_BYTES = int(limits["output_bytes"])


# ------------------------------------------------------------------------- data


def load_tasks() -> dict[int, dict[str, Any]]:
    dataset = _prepare_data().load_local_dataset()
    return {int(row["task_id"]): dict(row) for row in dataset}


def load_manifest(config: Mapping[str, Any]) -> list[dict[str, str]]:
    path = config["manifest_path"]
    if not path.is_file():
        raise ExperimentError(f"Manifest does not exist: {path}")
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != MANIFEST_FIELDS:
            raise ExperimentError(f"Manifest header must be {MANIFEST_FIELDS}, found {reader.fieldnames}")
        return list(reader)


def select_rows(
    manifest: Sequence[Mapping[str, str]],
    task_ids: Sequence[int] | None = None,
    limit_tasks: int | None = None,
) -> list[Mapping[str, str]]:
    """Restrict a manifest to given tasks and/or to its first N tasks (smoke runs)."""
    rows = list(manifest)
    if task_ids:
        wanted = set(task_ids)
        unknown = wanted - {int(row["task_id"]) for row in rows}
        if unknown:
            raise ExperimentError(f"Tasks are absent from the manifest: {sorted(unknown)}")
        rows = [row for row in rows if int(row["task_id"]) in wanted]
    if limit_tasks is not None:
        ordered: list[int] = []
        for row in rows:
            task_id = int(row["task_id"])
            if task_id not in ordered:
                ordered.append(task_id)
        kept = set(ordered[:limit_tasks])
        rows = [row for row in rows if int(row["task_id"]) in kept]
    return rows


def _safe_relative(path_text: str) -> bool:
    path = Path(path_text)
    return not path.is_absolute() and ".." not in path.parts and path.parts[:1] == ("artifacts",)


def validate_manifest(
    config: Mapping[str, Any],
    manifest: Sequence[Mapping[str, str]],
    tasks: Mapping[int, Mapping[str, Any]],
    *,
    check_totals: bool = True,
) -> None:
    """Check the manifest structurally; raise one error listing every problem."""
    pilot = _pilot()
    errors: list[str] = []
    ids = [row["mutation_id"] for row in manifest]
    for mutation_id, count in Counter(ids).items():
        if count > 1:
            errors.append(f"duplicate mutation_id: {mutation_id}")

    sample_path = PROJECT_ROOT / config.get("sample_manifest", "data/manifests/sample_seed_42.csv")
    sample_index = {int(row["task_id"]): row["sample_index"] for row in read_csv(sample_path)}

    per_task: dict[int, list[Mapping[str, str]]] = {}
    for row in manifest:
        label = row["mutation_id"]
        try:
            task_id = int(row["task_id"])
        except ValueError:
            errors.append(f"{label}: task_id is not an integer")
            continue
        per_task.setdefault(task_id, []).append(row)
        task = tasks.get(task_id)
        if task is None:
            errors.append(f"{label}: task {task_id} is absent from the dataset")
            continue
        if sample_index.get(task_id) != row["sample_index"]:
            errors.append(f"{label}: sample_index does not match the sample manifest")
        group, mutation_type = row["group"], row["mutation_type"]
        if group == "main" and mutation_type not in MAIN_TYPES:
            errors.append(f"{label}: unknown main mutation_type {mutation_type!r}")
        elif group == "control" and mutation_type != CONTROL_TYPE:
            errors.append(f"{label}: control rows must have mutation_type {CONTROL_TYPE!r}")
        elif group not in {"main", "control"}:
            errors.append(f"{label}: unknown group {group!r}")
        if not row["change_note"].strip() or not row["counterexample_note"].strip():
            errors.append(f"{label}: change_note and counterexample_note must be filled")

        if not _safe_relative(row["code_path"]) or not _safe_relative(row["counterexample_path"]):
            errors.append(f"{label}: paths must be relative and stay inside artifacts/")
            continue
        code_path = PROJECT_ROOT / row["code_path"]
        counterexample_path = PROJECT_ROOT / row["counterexample_path"]
        if not code_path.is_file() or not counterexample_path.is_file():
            errors.append(f"{label}: missing code or counterexample file")
            continue
        source = code_path.read_text(encoding="utf-8")
        try:
            ast.parse(source)
            counter_tree = ast.parse(counterexample_path.read_text(encoding="utf-8"))
        except SyntaxError as error:
            errors.append(f"{label}: syntax error: {error.msg}")
            continue
        if len(counter_tree.body) != 1 or not isinstance(counter_tree.body[0], ast.Assert):
            errors.append(f"{label}: counterexample must contain exactly one assert")
        try:
            if group == "main":
                function_name = pilot.target_function(task)
                if source.strip() == task["code"].strip():
                    errors.append(f"{label}: mutant is identical to the reference")
                elif pilot._function_signature(source, function_name) != pilot._function_signature(
                    task["code"], function_name
                ):
                    errors.append(f"{label}: mutant changed the function signature")
            elif group == "control":
                # Pilot controls come from generate_hardcode() (*args signature); the
                # controls of later tasks come from generate_task_hardcode(), which
                # keeps the reference signature and supports wrapped stock asserts.
                after_pilot = int(row["sample_index"]) >= pilot.PILOT_SIZE
                if after_pilot:
                    function_name = pilot.task_target_function(task)
                    if pilot._function_signature(source, function_name) != pilot._function_signature(
                        task["code"], function_name
                    ):
                        errors.append(f"{label}: control changed the function signature")
                    expected_control = pilot.generate_task_hardcode(task)
                else:
                    expected_control = pilot.generate_hardcode(task)
                if source.strip() != expected_control.strip():
                    errors.append(f"{label}: hardcode differs from its generated reference")
        except (pilot.PilotError, ValueError, SyntaxError) as error:
            errors.append(f"{label}: {error}")

    expected = config.get("expected", {})
    main_per_task = expected.get("main_per_task")
    control_per_task = expected.get("control_per_task")
    for task_id, rows in per_task.items():
        main_types = [row["mutation_type"] for row in rows if row["group"] == "main"]
        controls = sum(row["group"] == "control" for row in rows)
        if main_per_task is not None and len(main_types) != main_per_task:
            errors.append(f"task {task_id}: expected {main_per_task} main mutants, found {len(main_types)}")
        if len(set(main_types)) != len(main_types):
            errors.append(f"task {task_id}: main mutants must have different types")
        if control_per_task is not None and controls != control_per_task:
            errors.append(f"task {task_id}: expected {control_per_task} control, found {controls}")

    if check_totals:
        observed = {
            "tasks": len(per_task),
            "main": sum(row["group"] == "main" for row in manifest),
            "control": sum(row["group"] == "control" for row in manifest),
        }
        for key, value in observed.items():
            if key in expected and expected[key] != value:
                errors.append(f"expected {expected[key]} {key}, found {value}")

    if errors:
        shown = "\n  - ".join(errors[:40])
        more = f"\n  ... and {len(errors) - 40} more" if len(errors) > 40 else ""
        raise ExperimentError(f"Manifest has {len(errors)} problem(s):\n  - {shown}{more}")


# -------------------------------------------------------------------- execution


def sandbox_available() -> tuple[bool, str]:
    """Probe the sandbox once: bwrap may exist yet be forbidden (e.g. plain Docker)."""
    if sys.platform != "linux":
        return False, f"sandbox needs Linux, found {sys.platform}"
    if shutil.which("bwrap") is None:
        return False, "bwrap is not installed"
    result = _pilot().run_in_sandbox("def probe(): return 1", "assert probe() == 1")
    if result.status != "pass":
        return False, f"bwrap cannot start: {result.stderr.strip()[:200] or result.status}"
    return True, "ok"


def require_sandbox() -> None:
    available, reason = sandbox_available()
    if not available:
        raise ExperimentError(
            f"Sandbox is unavailable ({reason}). Candidate code is never executed on the host; "
            "use the Docker image (see README) or the control commands: summarize, check."
        )


def timed_run(source: str, tests: str, retries: int) -> TimedRun:
    """Run once in the sandbox; repeat only on infrastructure errors."""
    pilot = _pilot()
    attempts = 0
    while True:
        attempts += 1
        started = time.perf_counter()
        result = pilot.run_in_sandbox(source, tests)
        seconds = time.perf_counter() - started
        if result.status != INFRA_STATUS or attempts > retries:
            return TimedRun(result.status, seconds, attempts)


def row_status(row: Mapping[str, str]) -> str:
    """Classify one mutant row; infrastructure failures are never scorer errors.

    The rule matches scripts/analyze_results.py: a row is excluded when the mutant
    run or either counterexample run hit the infrastructure, or when the
    counterexample does not prove the mutant wrong. A reference that fails its own
    stock tests is reported separately as a false rejection, not as an exclusion.
    """
    if INFRA_STATUS in [row[field] for field in ROW_STATUS_FIELDS]:
        return "infra_error"
    if row["reference_counterexample_status"] != "pass" or row["mutant_counterexample_status"] == "pass":
        return "invalid_counterexample"
    return "ok"


def stub_source(reference_code: str) -> str:
    """Replace every top-level function of the reference with `return None`."""
    tree = ast.parse(reference_code)
    names = [node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if not names:
        raise ExperimentError("Reference solution defines no top-level function")
    return "".join(f"def {name}(*args, **kwargs):\n    return None\n\n" for name in names)


def _bool_text(value: bool | None) -> str:
    return "" if value is None else str(value).lower()


def run_reference(config: Mapping[str, Any], tasks: Mapping[int, Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Stock tests against every reference solution and every `return None` stub."""
    pilot = _pilot()
    retries = int(config["infra_retries"])
    rows: list[dict[str, Any]] = []
    for index, (task_id, task) in enumerate(tasks.items(), start=1):
        stock_tests = "\n".join(task["test_list"])
        candidates = {
            "reference": pilot._source_with_imports(task, task["code"]),
            "stub": pilot._source_with_imports(task, stub_source(task["code"])),
        }
        for kind, source in candidates.items():
            run = timed_run(source, stock_tests, retries)
            rows.append(
                {
                    "task_id": task_id,
                    "solution_kind": kind,
                    "status": run.status,
                    "stock_tests_passed": _bool_text(run.status == "pass"),
                    "seconds": f"{run.seconds:.3f}",
                    "attempts": run.attempts,
                }
            )
        if index % 50 == 0 or index == len(tasks):
            print(f"Reference/stub: {index}/{len(tasks)} tasks")
    return rows


def run_main(
    config: Mapping[str, Any],
    manifest: Sequence[Mapping[str, str]],
    tasks: Mapping[int, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Stock tests and counterexamples for every manifest row."""
    pilot = _pilot()
    retries = int(config["infra_retries"])
    extra_dir: Path | None = config["extra_tests_path"]
    reference_stock_cache: dict[int, TimedRun] = {}
    reference_extra_cache: dict[int, TimedRun] = {}
    rows: list[dict[str, Any]] = []
    for index, mutation in enumerate(manifest, start=1):
        task_id = int(mutation["task_id"])
        task = tasks[task_id]
        started = time.perf_counter()
        stock_tests = "\n".join(task["test_list"])
        reference = pilot._source_with_imports(task, task["code"])
        mutant = pilot._source_with_imports(task, (PROJECT_ROOT / mutation["code_path"]).read_text(encoding="utf-8"))
        counterexample = (PROJECT_ROOT / mutation["counterexample_path"]).read_text(encoding="utf-8")

        cached = reference_stock_cache.get(task_id)
        if cached is None or cached.status == INFRA_STATUS:
            cached = reference_stock_cache[task_id] = timed_run(reference, stock_tests, retries)
        runs = {
            "reference_stock_status": cached,
            "mutant_stock_status": timed_run(mutant, stock_tests, retries),
            "reference_counterexample_status": timed_run(reference, counterexample, retries),
            "mutant_counterexample_status": timed_run(mutant, counterexample, retries),
        }
        row: dict[str, Any] = {field: mutation[field] for field in RUN_FIELDS[:5]}
        row.update({field: run.status for field, run in runs.items()})
        mutant_stock = runs["mutant_stock_status"]
        row["stock_tests_passed"] = _bool_text(mutant_stock.status == "pass")
        row["counterexample_proves_wrong"] = _bool_text(
            row["reference_counterexample_status"] == "pass" and row["mutant_counterexample_status"] != "pass"
        )
        row["mutant_counterexample_failure"] = row["mutant_counterexample_status"]
        row["status"] = row_status(row)
        row["mutant_stock_seconds"] = f"{mutant_stock.seconds:.3f}"
        row["attempts"] = max(run.attempts for run in runs.values())

        if extra_dir is not None:
            extra_path = extra_dir / f"{task_id}.py"
            if extra_path.is_file():
                extra_tests = extra_path.read_text(encoding="utf-8")
                reference_extra = reference_extra_cache.get(task_id)
                if reference_extra is None or reference_extra.status == INFRA_STATUS:
                    reference_extra = reference_extra_cache[task_id] = timed_run(reference, extra_tests, retries)
                mutant_extra = timed_run(mutant, extra_tests, retries)
                row["reference_extra_status"] = reference_extra.status
                row["mutant_extra_status"] = mutant_extra.status
                undefined = INFRA_STATUS in {mutant_stock.status, mutant_extra.status}
                row["extended_tests_passed"] = _bool_text(
                    None if undefined else mutant_stock.status == "pass" and mutant_extra.status == "pass"
                )
            else:
                row.update({field: "" for field in EXTRA_FIELDS})
        row["total_seconds"] = f"{time.perf_counter() - started:.3f}"
        rows.append(row)
        if index % 25 == 0 or index == len(manifest):
            print(f"Mutants: {index}/{len(manifest)}")
    return rows


def _stock_calls(pilot: Any, task: Mapping[str, Any]) -> list[ast.Call]:
    """The call to the tested function inside every stock assert, wrapped or not."""
    function_name = pilot.task_target_function(task)
    calls = []
    for test in task["test_list"]:
        found = [
            node
            for node in ast.walk(ast.parse(test))
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == function_name
        ]
        if len(found) != 1:
            raise pilot.PilotError(f"Expected one call to {function_name} in a stock test of task {task['task_id']}")
        calls.append(found[0])
    return calls


def _wrapped_edge_test_count(pilot: Any, task: Mapping[str, Any]) -> int:
    """pilot._edge_test_count for asserts such as `assert set(f(x)) == ...` or math.isclose(f(x), ...)."""
    count = 0
    for call in _stock_calls(pilot, task):
        values = [ast.literal_eval(argument) for argument in call.args]
        values += [ast.literal_eval(keyword.value) for keyword in call.keywords]
        if any(pilot._is_edge_value(value) for value in values):
            count += 1
    return count


def _wrapped_answer_category(pilot: Any, task: Mapping[str, Any]) -> tuple[str, str]:
    """pilot._answer_category for wrapped asserts: the type returned by the tested function itself."""
    marker = "__MBPP_TYPES__"
    expressions = ", ".join(ast.unparse(call) for call in _stock_calls(pilot, task))
    tests = (
        "import json\n"
        f"values = [{expressions}]\n"
        f"print({marker!r} + json.dumps([type(value).__name__ for value in values]))\n"
    )
    result = pilot.run_in_sandbox(pilot._source_with_imports(task, task["code"]), tests)
    marker_line = next((line for line in result.stdout.splitlines() if line.startswith(marker)), None)
    if result.status != "pass" or marker_line is None:
        raise pilot.PilotError(f"Cannot determine answer type for task {task['task_id']}: {result.status}")
    names = json.loads(marker_line[len(marker):])
    exact = names[0] if len(set(names)) == 1 else "mixed"
    if exact in {"mixed", "int", "float", "bool", "str"}:
        return exact, exact
    return exact, "list/tuple" if exact in {"list", "tuple"} else "other"


def task_properties(
    config: Mapping[str, Any],
    manifest: Sequence[Mapping[str, str]],
    tasks: Mapping[int, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Answer type and edge-test coverage, with the definitions used by the pilot.

    The tested call is located inside the assert, so `assert set(f(x)) == ...` reports
    the type returned by `f`; the pilot helpers remain as a fallback.
    """
    pilot = _pilot()
    retries = int(config["infra_retries"])
    seen: dict[int, str] = {}
    for row in manifest:
        seen.setdefault(int(row["task_id"]), row["sample_index"])
    rows: list[dict[str, Any]] = []
    for task_id, sample_index in seen.items():
        task = tasks[task_id]
        exact, category = "unknown", "unknown"
        for answer_category in (lambda item: _wrapped_answer_category(pilot, item), pilot._answer_category):
            for _ in range(retries + 1):
                try:
                    exact, category = answer_category(task)
                    break
                except (pilot.PilotError, ValueError, SyntaxError):
                    continue
            if exact != "unknown":
                break
        edge_count: int | str = ""
        for edge_test_count in (lambda item: _wrapped_edge_test_count(pilot, item), pilot._edge_test_count):
            try:
                edge_count = edge_test_count(task)
                break
            except (pilot.PilotError, ValueError, SyntaxError):
                continue
        rows.append(
            {
                "sample_index": sample_index,
                "task_id": task_id,
                "answer_type": exact,
                "answer_category": category,
                "edge_test_count": edge_count,
                "has_edge_test": "" if edge_count == "" else _bool_text(int(edge_count) > 0),
            }
        )
    return rows


# ---------------------------------------------------------------------- summary


def wilson_interval(successes: int, total: int, z: float = 1.959963984540054) -> list[float]:
    """Same formula as pilot.wilson_interval; duplicated to keep control mode stdlib-only."""
    if total == 0:
        return [0.0, 0.0]
    proportion = successes / total
    denominator = 1 + z * z / total
    center = (proportion + z * z / (2 * total)) / denominator
    margin = z * math.sqrt(proportion * (1 - proportion) / total + z * z / (4 * total * total)) / denominator
    return [center - margin, center + margin]


def _rate(rows: Sequence[Mapping[str, str]]) -> dict[str, Any]:
    passed = sum(row["stock_tests_passed"] == "true" for row in rows)
    return {
        "passed": passed,
        "total": len(rows),
        "rate": passed / len(rows) if rows else None,
        "wilson_95": wilson_interval(passed, len(rows)) if rows else None,
    }


def summarize_runs(rows: Sequence[Mapping[str, str]]) -> dict[str, Any]:
    """Runner-level integrity summary; the full statistics belong to the analysis scripts."""
    statuses = Counter(row_status(row) for row in rows)
    valid = [row for row in rows if row_status(row) == "ok"]
    main = [row for row in valid if row["group"] == "main"]
    control = [row for row in valid if row["group"] == "control"]
    return {
        "rows": len(rows),
        "tasks": len({row["task_id"] for row in rows}),
        "row_status": {status: statuses.get(status, 0) for status in ROW_STATUSES},
        "excluded_mutation_ids": sorted(row["mutation_id"] for row in rows if row_status(row) != "ok"),
        "main_false_passes": _rate(main),
        "main_false_passes_by_type": {
            mutation_type: _rate([row for row in main if row["mutation_type"] == mutation_type])
            for mutation_type in sorted(MAIN_TYPES)
        },
        "hardcode_false_passes": _rate(control),
    }


def summarize_reference(rows: Sequence[Mapping[str, str]]) -> dict[str, Any]:
    summary: dict[str, Any] = {"tasks": len({row["task_id"] for row in rows})}
    for kind in ("reference", "stub"):
        subset = [row for row in rows if row["solution_kind"] == kind]
        defined = [row for row in subset if row["status"] != INFRA_STATUS]
        summary[kind] = {
            **_rate(defined),
            "infra_errors": len(subset) - len(defined),
            "status": dict(sorted(Counter(row["status"] for row in subset).items())),
        }
    return summary


def build_summary(config: Mapping[str, Any]) -> dict[str, Any]:
    paths = config["output_paths"]
    summary: dict[str, Any] = {"config": config["name"], "inputs": {}}
    if paths["main_runs"].is_file():
        summary["main_runs"] = summarize_runs(read_csv(paths["main_runs"]))
        summary["inputs"]["main_runs_sha256"] = file_sha256(paths["main_runs"])
    if paths["reference_runs"].is_file():
        summary["reference_runs"] = summarize_reference(read_csv(paths["reference_runs"]))
        summary["inputs"]["reference_runs_sha256"] = file_sha256(paths["reference_runs"])
    if len(summary) == 2:
        raise ExperimentError("No saved results to summarize; run the experiment first")
    return summary


def check_results(config: Mapping[str, Any]) -> list[str]:
    """Control run without a sandbox: validate saved results and recompute the summary."""
    paths = config["output_paths"]
    problems: list[str] = []

    def columns(path: Path, required: Sequence[str]) -> list[dict[str, str]]:
        if not path.is_file():
            problems.append(f"missing file: {display_path(path)}")
            return []
        rows = read_csv(path)
        absent = [field for field in required if rows and field not in rows[0]]
        if absent:
            problems.append(f"{path.name}: missing columns {absent}")
            return []
        return rows

    runs = columns(paths["main_runs"], RUN_FIELDS)
    reference = columns(paths["reference_runs"], REFERENCE_FIELDS)
    properties = columns(paths["task_properties"], PROPERTY_FIELDS)

    allowed = CANDIDATE_STATUSES | {INFRA_STATUS}
    for row in runs:
        unknown = {row[field] for field in STATUS_FIELDS} - allowed
        if unknown:
            problems.append(f"{row['mutation_id']}: unknown statuses {sorted(unknown)}")
        if row["status"] != row_status(row):
            problems.append(f"{row['mutation_id']}: status column disagrees with the run statuses")
    ids = [row["mutation_id"] for row in runs]
    if len(set(ids)) != len(ids):
        problems.append("main_runs: duplicate mutation_id")

    manifest_path = config["manifest_path"]
    if runs and manifest_path.is_file():
        manifest_ids = [row["mutation_id"] for row in read_csv(manifest_path)]
        if sorted(manifest_ids) != sorted(ids):
            problems.append("main_runs: mutation_id set differs from the manifest")
    if runs and properties:
        if {row["task_id"] for row in runs} != {row["task_id"] for row in properties}:
            problems.append("task_properties: task set differs from main_runs")
    if reference:
        kinds = Counter(row["solution_kind"] for row in reference)
        if set(kinds) != {"reference", "stub"} or kinds["reference"] != kinds["stub"]:
            problems.append(f"reference_runs: unexpected solution kinds {dict(kinds)}")

    if not paths["summary"].is_file():
        problems.append(f"missing file: {display_path(paths['summary'])}")
    elif not problems:
        saved = json.loads(paths["summary"].read_text(encoding="utf-8"))
        recomputed = json.loads(json.dumps(build_summary(config)))
        if saved != recomputed:
            differing = sorted(key for key in set(saved) | set(recomputed) if saved.get(key) != recomputed.get(key))
            problems.append(f"summary does not reproduce from the saved runs (sections: {differing})")
    return problems


# --------------------------------------------------------------------- metadata


def git_commit() -> dict[str, Any]:
    """Read the commit without requiring the git binary (absent in the Docker image)."""
    git_dir = PROJECT_ROOT / ".git"
    commit: str | None = None
    try:
        head = (git_dir / "HEAD").read_text(encoding="utf-8").strip()
        if head.startswith("ref: "):
            reference = head[5:]
            ref_path = git_dir / reference
            if ref_path.is_file():
                commit = ref_path.read_text(encoding="utf-8").strip()
            elif (git_dir / "packed-refs").is_file():
                for line in (git_dir / "packed-refs").read_text(encoding="utf-8").splitlines():
                    if line.endswith(" " + reference):
                        commit = line.split(" ", 1)[0]
        else:
            commit = head
    except OSError:
        pass
    dirty: bool | None = None
    if shutil.which("git"):
        try:
            status = subprocess.run(
                ["git", "status", "--porcelain"], cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=10
            )
            if status.returncode == 0:
                dirty = bool(status.stdout.strip())
        except (OSError, subprocess.SubprocessError):
            pass
    return {"commit": commit, "dirty": dirty}


def _tool_version(command: Sequence[str]) -> str | None:
    try:
        output = subprocess.run(command, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return (output.stdout or output.stderr).strip() or None


def run_metadata(config: Mapping[str, Any], mode: str, started: datetime, seconds: float, rows: int) -> dict[str, Any]:
    import resource

    dataset_manifest = PROJECT_ROOT / "data" / "manifests" / "dataset.json"
    dataset = json.loads(dataset_manifest.read_text(encoding="utf-8")) if dataset_manifest.is_file() else {}
    children = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    own = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {
        "mode": mode,
        "started_at_utc": started.isoformat(timespec="seconds"),
        "wall_seconds": round(seconds, 2),
        "rows": rows,
        "peak_rss_kb": {"runner": own, "largest_child": children},
        "git": git_commit(),
        "config": {
            "name": config["name"],
            "path": display_path(Path(config["config_path"])),
            "sha256": config["config_sha256"],
            "limits": config["limits"],
            "infra_retries": config["infra_retries"],
            "seed": config.get("seed"),
            "extra_tests_dir": config.get("extra_tests_dir"),
        },
        "manifest": {"path": config["manifest"], "sha256": file_sha256(config["manifest_path"])},
        "dataset": {key: dataset.get(key) for key in ("dataset_id", "config", "split", "revision", "sha256")},
        "environment": {
            "platform": platform.platform(),
            "cpu_count": os.cpu_count(),
            "runner_python": platform.python_version(),
            "sandbox_python": _tool_version(["/usr/bin/python3", "--version"]),
            "bwrap": _tool_version(["bwrap", "--version"]),
        },
    }


def save_metadata(config: Mapping[str, Any], entry: Mapping[str, Any]) -> None:
    path = config["output_paths"]["metadata"]
    existing = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    existing[entry["mode"]] = entry
    write_json(path, existing)


# -------------------------------------------------------------------------- CLI


def command_validate(config: Mapping[str, Any], args: argparse.Namespace) -> None:
    manifest = load_manifest(config)
    validate_manifest(config, manifest, load_tasks())
    groups = Counter(row["group"] for row in manifest)
    print(f"Manifest is structurally valid: {len(manifest)} rows, {dict(groups)}")


def command_reference(config: Mapping[str, Any], args: argparse.Namespace) -> None:
    require_sandbox()
    apply_limits(config)
    tasks = load_tasks()
    if args.task_ids:
        tasks = {task_id: tasks[task_id] for task_id in args.task_ids}
    if args.limit_tasks is not None:
        tasks = dict(list(tasks.items())[: args.limit_tasks])
    started, clock = datetime.now(timezone.utc), time.perf_counter()
    rows = run_reference(config, tasks)
    write_csv(config["output_paths"]["reference_runs"], rows, REFERENCE_FIELDS)
    save_metadata(config, run_metadata(config, "reference", started, time.perf_counter() - clock, len(rows)))
    print(f"Reference runs: {config['output_paths']['reference_runs']}")


def command_main(config: Mapping[str, Any], args: argparse.Namespace) -> None:
    require_sandbox()
    apply_limits(config)
    tasks = load_tasks()
    manifest = load_manifest(config)
    filtered = bool(args.task_ids) or args.limit_tasks is not None
    selected = select_rows(manifest, args.task_ids, args.limit_tasks)
    validate_manifest(config, selected, tasks, check_totals=not filtered)
    started, clock = datetime.now(timezone.utc), time.perf_counter()
    rows = run_main(config, selected, tasks)
    properties = task_properties(config, selected, tasks)
    fields = RUN_FIELDS + (EXTRA_FIELDS if config["extra_tests_path"] is not None else [])
    write_csv(config["output_paths"]["main_runs"], rows, fields)
    write_csv(config["output_paths"]["task_properties"], properties, PROPERTY_FIELDS)
    save_metadata(config, run_metadata(config, "main", started, time.perf_counter() - clock, len(rows)))
    statuses = Counter(row["status"] for row in rows)
    print(f"Main runs: {config['output_paths']['main_runs']} {dict(statuses)}")


def command_summarize(config: Mapping[str, Any], args: argparse.Namespace) -> None:
    write_json(config["output_paths"]["summary"], build_summary(config))
    print(f"Summary: {config['output_paths']['summary']}")


def command_check(config: Mapping[str, Any], args: argparse.Namespace) -> None:
    problems = check_results(config)
    if problems:
        raise ExperimentError("Saved results failed the control check:\n  - " + "\n  - ".join(problems))
    print("Control check passed: saved results are consistent and the summary reproduces")


def command_all(config: Mapping[str, Any], args: argparse.Namespace) -> None:
    command_validate(config, args)
    command_reference(config, args)
    command_main(config, args)
    command_summarize(config, args)


COMMANDS = {
    "validate": command_validate,
    "reference": command_reference,
    "main": command_main,
    "summarize": command_summarize,
    "check": command_check,
    "all": command_all,
}


def _task_id_list(text: str) -> list[int]:
    return [int(part) for part in text.split(",") if part.strip()]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=sorted(COMMANDS))
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--output-dir", type=Path, help="write every output into this directory instead")
    parser.add_argument("--task-ids", type=_task_id_list, help="comma-separated task ids for a smoke run")
    parser.add_argument("--limit-tasks", type=int, help="use only the first N tasks for a smoke run")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        filtered = bool(args.task_ids) or args.limit_tasks is not None
        if filtered and args.output_dir is None and args.command in {"reference", "main", "all"}:
            raise ExperimentError("Smoke runs (--task-ids/--limit-tasks) need --output-dir to protect full results")
        output_dir = args.output_dir.resolve() if args.output_dir is not None else None
        config = load_config(args.config.resolve(), output_dir)
        COMMANDS[args.command](config, args)
    except (ExperimentError, OSError, ValueError) as error:
        print(f"Experiment failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
