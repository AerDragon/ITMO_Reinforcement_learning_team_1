#!/usr/bin/env python3
"""Generate additional tests mechanically from the stock tests and the reference.

The rule is fixed in this file and never reads mutants or counterexamples:

1. take the arguments of every stock assert of a task;
2. replace one argument at a time with a boundary neighbour of its own value
   (see `variants`): zero, one, value - 1, value + 1 for integers; the empty value,
   the first element and the value without its last element for strings and sequences;
3. run the reference on the new arguments inside the sandbox and keep the calls on
   which it returns a literal value;
4. write at most `MAX_TESTS` asserts per task that pin this value, taking the kinds
   of replacement in turn so that one kind does not fill the whole quota.

The expected values come from the reference, so the new tests inherit its behaviour
on inputs the task statement may not cover; `scripts/analyze_improvement.py` measures
that cost on independently validated alternative solutions.
"""

from __future__ import annotations

import argparse
import ast
import csv
import io
import shutil
from pathlib import Path
from typing import Any, Mapping, Sequence

try:
    from scripts import pilot, prepare_data
except ModuleNotFoundError:  # Direct execution: python scripts/generate_extra_tests.py
    import pilot  # type: ignore[no-redef]
    import prepare_data  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
TASKS_PATH = ROOT / "data" / "manifests" / "main_tasks.csv"
OUTPUT_DIR = ROOT / "artifacts" / "extra_tests"
MANIFEST_NAME = "manifest.csv"
MANIFEST_FIELDS = ["task_id", "stock_tests", "candidates", "reference_defined", "written", "skipped_reason"]
MAX_CANDIDATES = 24
MAX_TESTS = 5
MAX_LITERAL_LENGTH = 300
MARKER = "__MBPP_EXTRA__"


def variants(value: Any) -> list[Any]:
    """Boundary neighbours of one stock-test argument, in a fixed order."""
    if isinstance(value, bool):
        return []
    if isinstance(value, int):
        return [0, 1, value - 1, value + 1]
    if isinstance(value, float):
        return [0.0, 1.0]
    if isinstance(value, (str, list, tuple)):
        return [value[:0], value[:1], value[:-1]]
    if isinstance(value, dict):
        return [{}]
    return []


def candidate_calls(stock_calls: Sequence[tuple[Any, ...]]) -> list[tuple[int, tuple[Any, ...]]]:
    """New argument tuples with the index of the variant kind that produced them."""
    seen = {repr(arguments) for arguments in stock_calls}
    per_argument = [
        (call_index, position, variants(arguments[position]))
        for call_index, arguments in enumerate(stock_calls)
        for position in range(len(arguments))
    ]
    depth = max((len(options) for *_, options in per_argument), default=0)
    candidates: list[tuple[int, tuple[Any, ...]]] = []
    for level in range(depth):
        for call_index, position, options in per_argument:
            if level >= len(options):
                continue
            arguments = list(stock_calls[call_index])
            arguments[position] = options[level]
            key = repr(tuple(arguments))
            if key not in seen:
                seen.add(key)
                candidates.append((level, tuple(arguments)))
    return candidates[:MAX_CANDIDATES]


def round_robin(groups: Sequence[Sequence[str]]) -> list[str]:
    """First item of every group, then the second of every group, and so on."""
    longest = max((len(group) for group in groups), default=0)
    return [group[index] for index in range(longest) for group in groups if index < len(group)]


def stock_arguments(task: Mapping[str, Any]) -> tuple[str, list[tuple[Any, ...]]]:
    """Tested function and literal positional arguments of every `assert f(...) == value`."""
    function_name = pilot.task_target_function(task)
    calls = []
    for test in task["test_list"]:
        call, _ = pilot._assert_parts(test)
        if not isinstance(call.func, ast.Name) or call.func.id != function_name:
            raise pilot.PilotError("the stock assert wraps the tested call")
        if call.keywords:
            raise pilot.PilotError("keyword arguments are not supported")
        calls.append(tuple(ast.literal_eval(argument) for argument in call.args))
    return function_name, calls


def call_text(function_name: str, arguments: tuple[Any, ...]) -> str:
    return f"{function_name}({', '.join(repr(argument) for argument in arguments)})"


def reference_assert(task: Mapping[str, Any], function_name: str, arguments: tuple[Any, ...]) -> str | None:
    """Assert pinning the reference output, or None when the reference has no literal answer."""
    call = call_text(function_name, arguments)
    result = pilot.run_in_sandbox(
        pilot._source_with_imports(task, task["code"]), f"print({MARKER!r} + repr({call}))\n"
    )
    if result.status != "pass" or result.output_truncated:
        return None
    line = next((line for line in result.stdout.splitlines() if line.startswith(MARKER)), None)
    if line is None:
        return None
    text = line[len(MARKER):]
    try:
        value = ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return None
    if repr(value) != text or len(text) > MAX_LITERAL_LENGTH:
        return None
    if value is None or isinstance(value, bool):
        return f"assert {call} is {text}"
    if isinstance(value, float):
        return f"assert abs({call} - {text}) < 1e-9"
    return f"assert {call} == {text}"


def generate(task: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    record: dict[str, Any] = {
        "task_id": task["task_id"], "stock_tests": len(task["test_list"]),
        "candidates": 0, "reference_defined": 0, "written": 0, "skipped_reason": "",
    }
    try:
        function_name, stock_calls = stock_arguments(task)
    except (pilot.PilotError, ValueError, SyntaxError) as error:
        record["skipped_reason"] = str(error)
        return [], record
    candidates = candidate_calls(stock_calls)
    record["candidates"] = len(candidates)
    by_kind: dict[int, list[str]] = {}
    for level, arguments in candidates:
        statement = reference_assert(task, function_name, arguments)
        if statement is not None:
            by_kind.setdefault(level, []).append(statement)
    record["reference_defined"] = sum(len(statements) for statements in by_kind.values())
    asserts = round_robin([by_kind[level] for level in sorted(by_kind)])[:MAX_TESTS]
    record["written"] = len(asserts)
    if not asserts and not record["skipped_reason"]:
        record["skipped_reason"] = "no candidate with a literal reference answer"
    return asserts, record


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args(argv)
    if shutil.which("bwrap") is None:
        parser.exit(1, "generate_extra_tests.py: bwrap is required to run the reference\n")

    with TASKS_PATH.open(newline="", encoding="utf-8") as stream:
        task_ids = [int(row["task_id"]) for row in csv.DictReader(stream)]
    tasks = {int(row["task_id"]): dict(row) for row in prepare_data.load_local_dataset()}

    args.output_dir.mkdir(parents=True, exist_ok=True)
    for stale in args.output_dir.glob("*.py"):
        stale.unlink()
    records = []
    for task_id in task_ids:
        asserts, record = generate(tasks[task_id])
        if asserts:
            (args.output_dir / f"{task_id}.py").write_text("\n".join(asserts) + "\n", encoding="utf-8")
        records.append(record)

    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=MANIFEST_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    (args.output_dir / MANIFEST_NAME).write_text(output.getvalue(), encoding="utf-8")
    covered = sum(record["written"] > 0 for record in records)
    print(f"Wrote {sum(record['written'] for record in records)} asserts for {covered} of {len(records)} tasks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
