#!/usr/bin/env python3
"""Regenerate A2 hardcode controls using the runner's canonical generator."""

from __future__ import annotations

import csv
from pathlib import Path

try:
    from scripts import pilot, prepare_data
except ModuleNotFoundError:  # Direct execution: python scripts/generate_a2_controls.py
    import pilot  # type: ignore[no-redef]
    import prepare_data  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "artifacts/mutants/manifests/A2.csv"


def main() -> int:
    with MANIFEST_PATH.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    controls = [row for row in rows if row["group"] == "control"]
    if len(controls) != 20:
        raise ValueError(f"Expected 20 A2 controls, found {len(controls)}")
    tasks = {int(row["task_id"]): dict(row) for row in prepare_data.load_local_dataset()}
    for row in controls:
        source = pilot.generate_task_hardcode(tasks[int(row["task_id"])])
        (ROOT / row["code_path"]).write_text(source, encoding="utf-8")
    print(f"Regenerated {len(controls)} A2 controls with generate_task_hardcode().")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
