#!/usr/bin/env python3
"""Reproduce the practicum baseline verdicts for the audit slice in the sandbox.

Baseline rule: a solution is `correct` if it runs on the inputs of its examples
without raising an exception; the returned values are not compared with anything.
Each `assert X` example is executed as the bare expression `X`, with `math`
imported because some examples call `math.isclose`.
"""

from __future__ import annotations

import ast
import csv
import json
import sys
from pathlib import Path

try:
    from scripts import run_experiment as rx
except ModuleNotFoundError:  # Direct execution: python scripts/reproduce_baseline.py
    import run_experiment as rx  # type: ignore[no-redef]


AUDIT_ROOT = rx.PROJECT_ROOT / "audit"
OUTPUT_PATH = rx.PROJECT_ROOT / "artifacts" / "results" / "audit_baseline_reproduced.csv"
FIELDS = ["id", "run_status", "reproduced_verdict", "saved_verdict", "match"]


def examples_without_asserts(examples: list[str]) -> str:
    lines = ["import math"]
    for example in examples:
        for node in ast.parse(example).body:
            lines.append(ast.unparse(node.test if isinstance(node, ast.Assert) else node))
    return "\n".join(lines)


def reproduce(retries: int = 2) -> list[dict[str, str]]:
    objects = [json.loads(line) for line in (AUDIT_ROOT / "slice.jsonl").read_text(encoding="utf-8").splitlines() if line]
    with (AUDIT_ROOT / "baseline_predictions.csv").open(newline="", encoding="utf-8-sig") as stream:
        saved = {row["id"]: row["verdict"] for row in csv.DictReader(stream)}
    rows = []
    for item in objects:
        run = rx.timed_run(item["code"], examples_without_asserts(item["examples"]), retries)
        if run.status == rx.INFRA_STATUS:
            raise rx.ExperimentError(f"Infrastructure failure for {item['id']}")
        verdict = "correct" if run.status == "pass" else "incorrect"
        rows.append(
            {
                "id": item["id"],
                "run_status": run.status,
                "reproduced_verdict": verdict,
                "saved_verdict": saved[item["id"]],
                "match": str(verdict == saved[item["id"]]).lower(),
            }
        )
    return rows


def main() -> int:
    try:
        rx.require_sandbox()
        rows = reproduce()
    except rx.ExperimentError as error:
        print(f"Baseline reproduction failed: {error}", file=sys.stderr)
        return 1
    rx.write_csv(OUTPUT_PATH, rows, FIELDS)
    matches = sum(row["match"] == "true" for row in rows)
    print(f"Baseline reproduced for {matches}/{len(rows)} objects: {OUTPUT_PATH}")
    return 0 if matches == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
