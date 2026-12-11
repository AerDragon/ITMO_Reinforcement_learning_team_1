#!/usr/bin/env python3
"""Compare the stock tests with the stock tests plus the generated additional tests.

Reads the saved run of `configs/extended.json` for the mutants (no candidate code is
executed for them) and runs the validated alternative solutions on the additional
tests in the sandbox to measure the price of the improvement: correct solutions that
the extended scorer starts to reject.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Any, Sequence

try:
    from scripts import pilot, prepare_data
    from scripts.analysis_io import PROJECT_ROOT, RESULTS_ROOT, input_version, read_csv, write_csv, write_json
    from scripts.analysis_stats import proportion
except ModuleNotFoundError:  # Direct execution: python scripts/analyze_improvement.py
    import pilot  # type: ignore[no-redef]
    import prepare_data  # type: ignore[no-redef]
    from analysis_io import PROJECT_ROOT, RESULTS_ROOT, input_version, read_csv, write_csv, write_json  # type: ignore[no-redef]
    from analysis_stats import proportion  # type: ignore[no-redef]


EXTRA_DIR = PROJECT_ROOT / "artifacts" / "extra_tests"
ALTERNATIVES_DIR = PROJECT_ROOT / "artifacts" / "robustness" / "alternative_solutions"
MAIN_TYPES = ("boundary_shift", "operator_replacement", "edge_case_omission")
RUN_FIELDS = {
    "mutation_id", "task_id", "group", "mutation_type", "status", "stock_tests_passed",
    "reference_extra_status", "mutant_extra_status", "extended_tests_passed",
}
ALTERNATIVE_FIELDS = [
    "task_id", "independent_status", "stock_status", "extra_tests", "reference_extra_status",
    "alternative_extra_status", "rejected_before", "rejected_after",
]


def before_after(rows: Sequence[dict[str, str]]) -> dict[str, Any]:
    """Acceptance by the stock tests and by the extended tests for the same mutants."""
    before = sum(row["stock_tests_passed"] == "true" for row in rows)
    after = sum(row["accepted_after"] for row in rows)
    return {
        "before": proportion(before, len(rows)),
        "after": proportion(after, len(rows)),
        "caught_by_additional_tests": before - after,
        "mutants_with_additional_tests": sum(row["has_extra"] for row in rows),
    }


def analyze_mutants(runs_path: Path) -> dict[str, Any]:
    rows = []
    excluded = []
    for row in read_csv(runs_path, RUN_FIELDS):
        has_extra = bool(row["mutant_extra_status"])
        if row["status"] != "ok" or (has_extra and row["reference_extra_status"] != "pass"):
            excluded.append(row["mutation_id"])
            continue
        if has_extra and row["extended_tests_passed"] not in {"true", "false"}:
            excluded.append(row["mutation_id"])
            continue
        accepted_after = row["extended_tests_passed"] == "true" if has_extra else row["stock_tests_passed"] == "true"
        rows.append({**row, "has_extra": has_extra, "accepted_after": accepted_after})
    main = [row for row in rows if row["group"] == "main"]
    control = [row for row in rows if row["group"] == "control"]
    caught = sorted(
        row["mutation_id"] for row in rows if row["stock_tests_passed"] == "true" and not row["accepted_after"]
    )
    return {
        "main_false_passes": before_after(main),
        "main_false_passes_by_type": {
            kind: before_after([row for row in main if row["mutation_type"] == kind]) for kind in MAIN_TYPES
        },
        "hardcode_false_passes": before_after(control),
        "caught_mutation_ids": caught,
        "excluded_mutation_ids": sorted(excluded),
    }


def analyze_alternatives(results_path: Path) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Run every validated alternative on the additional tests of its task."""
    tasks = {int(row["task_id"]): dict(row) for row in prepare_data.load_local_dataset()}
    with (ALTERNATIVES_DIR / "manifest.csv").open(newline="", encoding="utf-8") as stream:
        sources = {row["task_id"]: row["code_path"] for row in csv.DictReader(stream)}
    fields = {"task_id", "independent_status", "reference_stock_status", "alternative_stock_status"}
    rows = []
    for row in read_csv(results_path, fields):
        if row["independent_status"] != "pass" or row["reference_stock_status"] != "pass":
            continue
        task = tasks[int(row["task_id"])]
        extra_path = EXTRA_DIR / f"{row['task_id']}.py"
        rejected_before = row["alternative_stock_status"] != "pass"
        record = {
            "task_id": row["task_id"], "independent_status": row["independent_status"],
            "stock_status": row["alternative_stock_status"], "extra_tests": "0",
            "reference_extra_status": "", "alternative_extra_status": "",
            "rejected_before": str(rejected_before).lower(), "rejected_after": str(rejected_before).lower(),
        }
        if extra_path.is_file():
            extra_tests = extra_path.read_text(encoding="utf-8")
            alternative = (ALTERNATIVES_DIR / sources[row["task_id"]]).read_text(encoding="utf-8")
            reference_status = pilot.run_in_sandbox(pilot._source_with_imports(task, task["code"]), extra_tests).status
            alternative_status = pilot.run_in_sandbox(pilot._source_with_imports(task, alternative), extra_tests).status
            if "sandbox_error" in {reference_status, alternative_status}:
                raise RuntimeError(f"sandbox failure on the additional tests of task {row['task_id']}")
            record.update({
                "extra_tests": str(len(extra_tests.splitlines())),
                "reference_extra_status": reference_status,
                "alternative_extra_status": alternative_status,
                "rejected_after": str(rejected_before or alternative_status != "pass").lower(),
            })
        rows.append(record)
    before = [row["task_id"] for row in rows if row["rejected_before"] == "true"]
    after = [row["task_id"] for row in rows if row["rejected_after"] == "true"]
    report = {
        "before": proportion(len(before), len(rows)),
        "after": proportion(len(after), len(rows)),
        "rejected_task_ids_before": sorted(map(int, before)),
        "newly_rejected_task_ids": sorted(int(task_id) for task_id in after if task_id not in before),
        "alternatives_with_additional_tests": sum(row["extra_tests"] != "0" for row in rows),
    }
    return report, rows


def coverage() -> dict[str, Any]:
    rows = read_csv(EXTRA_DIR / "manifest.csv", {"task_id", "written", "skipped_reason"})
    written = [int(row["written"]) for row in rows]
    return {
        "tasks": len(rows),
        "tasks_with_additional_tests": sum(count > 0 for count in written),
        "additional_asserts": sum(written),
        "tasks_without_additional_tests": sorted(int(row["task_id"]) for row in rows if row["written"] == "0"),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--runs", type=Path, default=RESULTS_ROOT / "extended_runs.csv")
    parser.add_argument("--alternative-results", type=Path, default=RESULTS_ROOT / "alternative_solutions_results.csv")
    parser.add_argument("--output-dir", type=Path, default=RESULTS_ROOT)
    args = parser.parse_args(argv)
    try:
        alternatives, alternative_rows = analyze_alternatives(args.alternative_results)
        report = {
            "experiment": "improvement",
            "inputs": {
                "runs": input_version(args.runs),
                "alternative_results": input_version(args.alternative_results),
                "additional_tests_manifest": input_version(EXTRA_DIR / "manifest.csv"),
            },
            "rule": "scripts/generate_extra_tests.py: boundary neighbours of stock-test arguments, "
                    "expected values taken from the reference; mutants and counterexamples are not read",
            "coverage": coverage(),
            **analyze_mutants(args.runs),
            "alternative_false_rejections": alternatives,
            "limitations": [
                "The rule was written after the authors had seen the mutants, although it does not read them.",
                "Expected values copy the reference, including its behaviour on inputs the statement does not cover.",
                "Ten alternatives from ten tasks are too few to estimate the false-rejection rate.",
            ],
        }
        write_json(args.output_dir / "improvement_metrics.json", report)
        write_csv(args.output_dir / "improvement_alternatives.csv", ALTERNATIVE_FIELDS, alternative_rows)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
