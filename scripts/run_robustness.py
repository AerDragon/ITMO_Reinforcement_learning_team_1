#!/usr/bin/env python3
"""Run and summarize the separately configured A4 robustness dataset."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

try:
    from scripts.analysis_stats import wilson_interval
except ModuleNotFoundError:  # Direct execution
    from analysis_stats import wilson_interval  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "artifacts/runs/a4/runs.csv"
OUTPUT_CSV = ROOT / "artifacts/results/robustness_results.csv"
OUTPUT_JSON = ROOT / "artifacts/results/a4_robustness_metrics.json"
ALTERNATIVE_RESULTS = ROOT / "artifacts/results/alternative_solutions_results.csv"
# Task 295 used to be excluded here; it has been replaced in the dataset itself
# (data/manifests/task_replacements.csv), so nothing is excluded now.
SEMANTICALLY_DISPUTED_TASKS: set[str] = set()


def rate(rows: list[dict[str, str]]) -> dict[str, object]:
    valid = [row for row in rows if row["status"] == "ok"]
    passed = sum(row["mutant_stock_status"] == "pass" for row in valid)
    total = sum(row["group"] == "main" for row in valid)
    if rows and rows[0]["group"] == "control":
        total = len(valid)
    return {
        "passed": passed,
        "total": total,
        "rate": passed / total if total else None,
        "wilson_95": list(wilson_interval(passed, total)) if total else None,
    }


def summarize() -> dict[str, object]:
    if not RUNS.is_file():
        raise FileNotFoundError(f"Missing runner results: {RUNS}")
    with RUNS.open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise ValueError("A4 runner results are empty")
    statuses = Counter(row["status"] for row in rows)
    if statuses.get("invalid_counterexample", 0) or statuses.get("infra_error", 0):
        raise ValueError(f"A4 results contain invalid or infrastructural rows: {dict(statuses)}")
    excluded = [row for row in rows if row["task_id"] in SEMANTICALLY_DISPUTED_TASKS]
    main = [row for row in rows if row["group"] == "main" and row["task_id"] not in SEMANTICALLY_DISPUTED_TASKS]
    controls = [row for row in rows if row["group"] == "control" and row["task_id"] not in SEMANTICALLY_DISPUTED_TASKS]
    by_type = {}
    for kind in sorted({row["mutation_type"] for row in main}):
        subset = [row for row in main if row["mutation_type"] == kind]
        by_type[kind] = rate(subset)
    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(RUNS, OUTPUT_CSV)
    report = {
        "scope": "A4 assigned tasks only; the 75-task result is artifacts/results/main_metrics.json",
        "rows": len(rows),
        "row_status": dict(statuses),
        "semantically_disputed_tasks_excluded": sorted(SEMANTICALLY_DISPUTED_TASKS),
        "excluded_rows": [row["mutation_id"] for row in excluded],
        "main_false_passes": rate(main),
        "main_false_passes_by_type": by_type,
        "hardcode_false_passes": rate(controls),
        "alternative_false_rejections": None,
        "improvement": None,
        "improvement_reason": "independent pre-registered task selection unavailable in this working session",
    }
    if ALTERNATIVE_RESULTS.is_file():
        with ALTERNATIVE_RESULTS.open(newline="", encoding="utf-8-sig") as stream:
            alternatives = list(csv.DictReader(stream))
        validated = [
            row for row in alternatives
            if row["independent_status"] == "pass" and row["reference_stock_status"] == "pass"
        ]
        false_rejections = sum(row["false_rejection"] == "true" for row in validated)
        total = len(validated)
        report["alternative_false_rejections"] = {
            "rejected": false_rejections,
            "total": total,
            "rate": false_rejections / total if total else None,
            "wilson_95": list(wilson_interval(false_rejections, total)) if total else None,
            "independently_validated": sum(row["independent_status"] == "pass" for row in alternatives),
        }
    OUTPUT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summarize-only", action="store_true", help="Use existing artifacts/runs/a4 results")
    args = parser.parse_args(argv)
    if not args.summarize_only:
        subprocess.run([sys.executable, str(ROOT / "scripts/prepare_a4_data.py")], cwd=ROOT, check=True)
        subprocess.run([sys.executable, str(ROOT / "scripts/prepare_a4_alternatives.py")], cwd=ROOT, check=True)
        subprocess.run(
            [sys.executable, str(ROOT / "scripts/run_experiment.py"), "all", "--config", "configs/a4.json"],
            cwd=ROOT,
            check=True,
        )
        subprocess.run([sys.executable, str(ROOT / "scripts/run_alternative_solutions.py")], cwd=ROOT, check=True)
    report = summarize()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
