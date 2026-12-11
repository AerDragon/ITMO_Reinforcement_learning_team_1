#!/usr/bin/env python3
"""Validate A4 alternatives independently, then check them on stock tests."""

from __future__ import annotations

import csv
import json
import time
from pathlib import Path

try:
    from scripts import pilot, prepare_data
except ModuleNotFoundError:  # Direct execution
    import pilot  # type: ignore[no-redef]
    import prepare_data  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
ALT_ROOT = ROOT / "artifacts/robustness/alternative_solutions"
MANIFEST = ALT_ROOT / "manifest.csv"
RESULTS = ROOT / "artifacts/results/alternative_solutions_results.csv"
SUMMARY = ROOT / "artifacts/results/alternative_solutions_metrics.json"
FIELDS = ["task_id", "function_name", "independent_status", "reference_stock_status", "alternative_stock_status", "false_rejection", "seconds"]


def main() -> int:
    tasks = {int(row["task_id"]): dict(row) for row in prepare_data.load_local_dataset()}
    with MANIFEST.open(newline="", encoding="utf-8") as stream:
        alternatives = list(csv.DictReader(stream))
    output = []
    for row in alternatives:
        task_id = int(row["task_id"])
        task = tasks[task_id]
        source = (ALT_ROOT / row["code_path"]).read_text(encoding="utf-8")
        independent = (ALT_ROOT / row["independent_tests_path"]).read_text(encoding="utf-8")
        candidate = pilot._source_with_imports(task, source)
        independent_result = pilot.run_in_sandbox(candidate, independent)
        if independent_result.status != "pass":
            reference = pilot._source_with_imports(task, task["code"])
            ref_result = pilot.run_in_sandbox(reference, "\n".join(task["test_list"]))
            output.append({
                "task_id": str(task_id), "function_name": row["function_name"],
                "independent_status": independent_result.status,
                "reference_stock_status": ref_result.status,
                "alternative_stock_status": "not_run", "false_rejection": "false", "seconds": "",
            })
            continue
        stock = "\n".join(task["test_list"])
        ref_result = pilot.run_in_sandbox(pilot._source_with_imports(task, task["code"]), stock)
        started = time.perf_counter()
        alt_result = pilot.run_in_sandbox(candidate, stock)
        elapsed = time.perf_counter() - started
        false_rejection = ref_result.status == "pass" and alt_result.status != "pass"
        output.append({
            "task_id": str(task_id), "function_name": row["function_name"],
            "independent_status": independent_result.status,
            "reference_stock_status": ref_result.status,
            "alternative_stock_status": alt_result.status,
            "false_rejection": str(false_rejection).lower(),
            "seconds": f"{elapsed:.6f}",
        })
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    with RESULTS.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(output)
    valid = [row for row in output if row["independent_status"] == "pass" and row["reference_stock_status"] == "pass"]
    rejected = sum(row["false_rejection"] == "true" for row in valid)
    report = {
        "alternatives": len(output), "independently_validated": len(valid),
        "false_rejections": rejected, "denominator": len(valid),
        "rate": rejected / len(valid) if valid else None,
        "limitations": "Contract checks are manually specified for each task; conclusions apply only to these examples.",
    }
    SUMMARY.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
