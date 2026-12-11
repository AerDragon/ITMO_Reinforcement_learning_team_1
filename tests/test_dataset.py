from __future__ import annotations

import ast
import csv
from pathlib import Path

import pytest

from scripts import build_manifest, pilot, prepare_data

ROOT = Path(__file__).resolve().parents[1]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def test_main_task_selection_follows_seed_and_recorded_replacements() -> None:
    seed_rows = read_csv(ROOT / "data/manifests/sample_seed_42.csv")
    tasks = read_csv(ROOT / "data/manifests/main_tasks.csv")
    assert len(tasks) == 75
    replacements = read_csv(ROOT / "data/manifests/task_replacements.csv")
    indexes = set(range(75))
    for replacement in replacements:
        old_index = int(replacement["old_sample_index"])
        new_index = int(replacement["new_sample_index"])
        assert seed_rows[old_index]["task_id"] == replacement["old_task_id"]
        assert seed_rows[new_index]["task_id"] == replacement["new_task_id"]
        assert replacement["reason"].strip()
        indexes.remove(old_index)
        indexes.add(new_index)
    assert [int(row["sample_index"]) for row in tasks] == sorted(indexes)
    assert [(row["sample_index"], row["row_index"], row["task_id"]) for row in tasks] == [
        (seed_rows[index]["sample_index"], seed_rows[index]["row_index"], seed_rows[index]["task_id"])
        for index in sorted(indexes)
    ]
    assert {"prompt", "code", "function_name", "test_imports"} <= set(tasks[0])
    assert "test_list" not in tasks[0]
    assert all(row["prompt"].strip() and row["code"].strip() and row["function_name"].strip() for row in tasks)


def test_task_assignment_matches_task_table() -> None:
    assignments = read_csv(ROOT / "data/manifests/task_assignment.csv")
    tasks = read_csv(ROOT / "data/manifests/main_tasks.csv")
    assert [(row["owner"], int(row["start_sample_index"]), int(row["end_sample_index"])) for row in assignments] == [
        ("Pilot", 0, 19), ("A1", 20, 29), ("A2", 30, 49), ("A3", 50, 75), ("A4", 65, 77)
    ]
    for row in tasks:
        assignment = next(item for item in assignments if item["owner"] == row["owner"])
        assert int(assignment["start_sample_index"]) <= int(row["sample_index"]) <= int(assignment["end_sample_index"])


def test_each_task_has_two_distinct_types_and_owner_quotas_hold() -> None:
    tasks = read_csv(ROOT / "data/manifests/main_tasks.csv")
    type_fields = ("assigned_main_type_1", "assigned_main_type_2")
    main_types = {"boundary_shift", "operator_replacement", "edge_case_omission"}
    for row in tasks:
        assert row[type_fields[0]] != row[type_fields[1]]
        assert {row[type_fields[0]], row[type_fields[1]]} <= main_types

    assignments = read_csv(ROOT / "data/manifests/task_assignment.csv")
    for assignment in assignments:
        owned = [row for row in tasks if row["owner"] == assignment["owner"]]
        observed = {
            mutation_type: sum(row[field] == mutation_type for row in owned for field in type_fields)
            for mutation_type in main_types
        }
        assert sum(observed.values()) == 2 * int(assignment["task_count"])
        assert observed == {
                "boundary_shift": int(assignment["boundary_shift"]),
                "operator_replacement": int(assignment["operator_replacement"]),
                "edge_case_omission": int(assignment["edge_case_omission"]),
        }


def test_manifest_builder_rejects_duplicate_ids(tmp_path: Path) -> None:
    path = tmp_path / "duplicate.csv"
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=build_manifest.FIELDS)
        writer.writeheader()
        row = dict.fromkeys(build_manifest.FIELDS, "x")
        row.update(mutation_id="same", sample_index="0", task_id="1", group="main", mutation_type="boundary_shift")
        writer.writerow(row)
        writer.writerow(row)
    with pytest.raises(build_manifest.ManifestError, match="Duplicate mutation_id"):
        build_manifest.read_rows([path])


def test_manifest_builder_refuses_missing_artifact_sources(tmp_path: Path) -> None:
    missing = tmp_path / "missing.csv"
    with pytest.raises(build_manifest.ManifestError, match="Missing source manifest"):
        build_manifest.read_rows([missing])


def test_manifest_validator_requires_two_main_types_and_one_control() -> None:
    rows = [
        {"mutation_id": "m1", "sample_index": "0", "task_id": "1", "group": "main", "mutation_type": "boundary_shift", "code_path": "artifacts/mutants/pilot_manifest.csv", "counterexample_path": "artifacts/mutants/pilot_manifest.csv"},
        {"mutation_id": "m2", "sample_index": "0", "task_id": "1", "group": "main", "mutation_type": "boundary_shift", "code_path": "artifacts/mutants/pilot_manifest.csv", "counterexample_path": "artifacts/mutants/pilot_manifest.csv"},
        {"mutation_id": "c", "sample_index": "0", "task_id": "1", "group": "control", "mutation_type": "hardcode", "code_path": "artifacts/mutants/pilot_manifest.csv", "counterexample_path": "artifacts/mutants/pilot_manifest.csv"},
    ]
    with pytest.raises(build_manifest.ManifestError, match="two different main"):
        build_manifest.validate_rows(rows)


def test_manifest_builder_enforces_task_pairs_and_coverage() -> None:
    tasks = read_csv(ROOT / "data/manifests/main_tasks.csv")
    rows = []
    for task in tasks:
        for mutation_type in (task["assigned_main_type_1"], task["assigned_main_type_2"]):
            rows.append({"task_id": task["task_id"], "group": "main", "mutation_type": mutation_type})
        rows.append({"task_id": task["task_id"], "group": "control", "mutation_type": "hardcode"})
    build_manifest.validate_main_assignments(rows)

    broken = [dict(row) for row in rows]
    broken[0]["mutation_type"] = "edge_case_omission"
    with pytest.raises(build_manifest.ManifestError, match="do not match assigned pair"):
        build_manifest.validate_main_assignments(broken)

    with pytest.raises(build_manifest.ManifestError, match="coverage"):
        build_manifest.validate_main_assignments(rows[:-3])


def test_pinned_dataset_contract_still_holds() -> None:
    dataset, stats = prepare_data.validate_dataset()
    assert len(dataset) == 257
    assert stats["total_tests"] == 776


def test_a2_manifest_has_full_quota_and_valid_artifact_paths() -> None:
    tasks = read_csv(ROOT / "data/manifests/main_tasks.csv")
    a2_task_ids = {row["task_id"] for row in tasks if row["owner"] == "A2"}
    rows = read_csv(ROOT / "artifacts/mutants/manifests/A2.csv")
    assert len(a2_task_ids) == 20
    assert len(rows) == 60
    assert {row["task_id"] for row in rows} == a2_task_ids
    assert sum(row["group"] == "main" for row in rows) == 40
    assert sum(row["group"] == "control" and row["mutation_type"] == "hardcode" for row in rows) == 20
    assert {
        mutation_type: sum(row["mutation_type"] == mutation_type for row in rows)
        for mutation_type in ("boundary_shift", "operator_replacement", "edge_case_omission")
    } == {"boundary_shift": 13, "operator_replacement": 13, "edge_case_omission": 14}
    build_manifest.validate_rows(rows)


def test_committed_main_manifest_is_the_current_build() -> None:
    rows = build_manifest.read_rows()
    build_manifest.validate_rows(rows)
    build_manifest.validate_main_assignments(rows)
    assert len(rows) == 225
    assert sum(row["group"] == "main" for row in rows) == 150
    assert {
        mutation_type: sum(row["mutation_type"] == mutation_type for row in rows)
        for mutation_type in ("boundary_shift", "operator_replacement", "edge_case_omission", "hardcode")
    } == {"boundary_shift": 50, "operator_replacement": 50, "edge_case_omission": 50, "hardcode": 75}
    assert build_manifest.TARGET.read_text(encoding="utf-8") == build_manifest.csv_text(rows)


def test_every_mutant_and_counterexample_file_belongs_to_the_manifest() -> None:
    rows = read_csv(build_manifest.TARGET)
    referenced = {row[field] for row in rows for field in ("code_path", "counterexample_path")}
    on_disk = {
        path.relative_to(ROOT).as_posix()
        for folder in ("artifacts/mutants", "artifacts/counterexamples")
        for path in (ROOT / folder).glob("[0-9]*/*.py")
    }
    assert on_disk == referenced


def test_control_counterexamples_use_inputs_absent_from_stock_tests() -> None:
    tasks = {int(row["task_id"]): dict(row) for row in prepare_data.load_local_dataset()}

    def calls(source: str, function_name: str) -> set[str]:
        return {
            ast.dump(node)
            for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == function_name
        }

    controls = [row for row in read_csv(build_manifest.TARGET) if row["group"] == "control"]
    assert len(controls) == 75
    for row in controls:
        task = tasks[int(row["task_id"])]
        function_name = pilot.task_target_function(task)
        stock = set().union(*(calls(test, function_name) for test in task["test_list"]))
        counterexample = calls((ROOT / row["counterexample_path"]).read_text(encoding="utf-8"), function_name)
        assert counterexample, row["mutation_id"]
        assert not counterexample & stock, row["mutation_id"]
