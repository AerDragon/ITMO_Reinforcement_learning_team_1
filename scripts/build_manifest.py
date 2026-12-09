#!/usr/bin/env python3
"""Combine the pilot and individual mutation manifests deterministically."""

from __future__ import annotations

import argparse
import csv
import io
from collections import Counter
from pathlib import Path
from typing import Iterable, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
TASKS_PATH = ROOT / "data/manifests/main_tasks.csv"
ASSIGNMENTS_PATH = ROOT / "data/manifests/task_assignment.csv"
FIELDS = [
    "mutation_id", "sample_index", "task_id", "group", "mutation_type",
    "code_path", "counterexample_path", "change_note", "counterexample_note",
]
SOURCES = [ROOT / "artifacts/mutants/pilot_manifest.csv"] + [
    ROOT / f"artifacts/mutants/manifests/{owner}.csv" for owner in ("A1", "A2", "A3", "A4")
]
TARGET = ROOT / "artifacts/mutants/main_manifest.csv"


class ManifestError(ValueError):
    """Invalid or incomplete manifest inputs."""


def read_rows(paths: Iterable[Path] = SOURCES) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for path in paths:
        if not path.is_file():
            try:
                label = path.relative_to(ROOT)
            except ValueError:
                label = path
            raise ManifestError(f"Missing source manifest: {label}")
        with path.open(newline="", encoding="utf-8") as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames != FIELDS:
                raise ManifestError(f"Unexpected fields in {path}: {reader.fieldnames}")
            rows.extend(dict(row) for row in reader)
    ids = [row["mutation_id"] for row in rows]
    duplicates = sorted(value for value, count in Counter(ids).items() if count > 1)
    if duplicates:
        raise ManifestError(f"Duplicate mutation_id values: {duplicates}")
    rows.sort(key=lambda row: (int(row["sample_index"]), row["group"], row["mutation_id"]))
    return rows


def validate_rows(rows: Sequence[Mapping[str, str]]) -> None:
    if not rows:
        raise ManifestError("No manifest rows")
    per_task: dict[int, list[Mapping[str, str]]] = {}
    for row in rows:
        task_id = int(row["task_id"])
        per_task.setdefault(task_id, []).append(row)
        for field in ("code_path", "counterexample_path"):
            path = Path(row[field])
            if path.is_absolute() or ".." in path.parts or not path.as_posix().startswith("artifacts/"):
                raise ManifestError(f"{row['mutation_id']}: unsafe {field} {row[field]!r}")
            if not (ROOT / path).is_file():
                raise ManifestError(f"{row['mutation_id']}: missing file {row[field]}")
        if row["group"] not in {"main", "control"}:
            raise ManifestError(f"{row['mutation_id']}: invalid group {row['group']!r}")
    for task_id, task_rows in per_task.items():
        main = [row for row in task_rows if row["group"] == "main"]
        controls = [row for row in task_rows if row["group"] == "control"]
        types = [row["mutation_type"] for row in main]
        if len(types) != 2 or len(set(types)) != 2:
            raise ManifestError(f"task {task_id}: expected two different main mutation types")
        if len(controls) != 1 or controls[0]["mutation_type"] != "hardcode":
            raise ManifestError(f"task {task_id}: expected exactly one hardcode control")


def validate_main_assignments(rows: Sequence[Mapping[str, str]], tasks_path: Path = TASKS_PATH) -> None:
    """Require every main task exactly once and enforce its predeclared type pair."""
    with tasks_path.open(newline="", encoding="utf-8") as stream:
        tasks = list(csv.DictReader(stream))
    task_ids = [row["task_id"] for row in tasks]
    if len(task_ids) != len(set(task_ids)):
        raise ManifestError("main_tasks.csv contains duplicate task_id values")
    actual: dict[str, list[str]] = {}
    for row in rows:
        actual.setdefault(row["task_id"], []).append(row["mutation_type"])
    if set(actual) != set(task_ids):
        raise ManifestError("Manifest task coverage does not match main_tasks.csv")
    for task in tasks:
        expected = {task["assigned_main_type_1"], task["assigned_main_type_2"]}
        observed = [row["mutation_type"] for row in rows if row["task_id"] == task["task_id"] and row["group"] == "main"]
        if len(observed) != 2 or set(observed) != expected or len(set(observed)) != len(observed):
            raise ManifestError(f"task {task['task_id']}: manifest types do not match assigned pair {sorted(expected)}")

    with ASSIGNMENTS_PATH.open(newline="", encoding="utf-8") as stream:
        assignments = list(csv.DictReader(stream))
    for assignment in assignments:
        owned = [task for task in tasks if task["owner"] == assignment["owner"]]
        if len(owned) != int(assignment["task_count"]):
            raise ManifestError(f"{assignment['owner']}: task coverage does not match task_assignment.csv")
        observed_counts = Counter(row["mutation_type"] for row in rows if row["task_id"] in {task["task_id"] for task in owned} and row["group"] == "main")
        for mutation_type, field in (("boundary_shift", "boundary_shift"), ("operator_replacement", "operator_replacement"), ("edge_case_omission", "edge_case_omission")):
            if observed_counts[mutation_type] != int(assignment[field]):
                raise ManifestError(f"{assignment['owner']}: observed {mutation_type} count does not match quota")


def csv_text(rows: Sequence[Mapping[str, str]]) -> str:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def build(paths: Iterable[Path] = SOURCES, target: Path = TARGET) -> list[dict[str, str]]:
    rows = read_rows(paths)
    validate_rows(rows)
    validate_main_assignments(rows)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(csv_text(rows), encoding="utf-8", newline="")
    return rows


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=TARGET)
    args = parser.parse_args(argv)
    try:
        rows = build(target=args.output)
    except (ManifestError, OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Wrote {len(rows)} rows to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())