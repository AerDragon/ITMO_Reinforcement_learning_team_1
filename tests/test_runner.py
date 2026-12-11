from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import pilot
from scripts import run_experiment as rx


PILOT_CONFIG = rx.PROJECT_ROOT / "configs" / "pilot.json"
RESULTS = rx.PROJECT_ROOT / "artifacts" / "results"


def published_runs() -> list[dict[str, str]]:
    return rx.read_csv(RESULTS / "pilot_runs.csv")


def as_runner_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Give published pilot rows the extra columns of the new runner."""
    return [
        {**row, "status": rx.row_status(row), "mutant_stock_seconds": "0.000", "total_seconds": "0.000", "attempts": "1"}
        for row in rows
    ]


def fake_sandbox(monkeypatch: pytest.MonkeyPatch, decide) -> None:
    monkeypatch.setattr(
        pilot,
        "run_in_sandbox",
        lambda source, tests: pilot.SandboxResult(decide(source, tests), None, "", "", False),
    )


# ------------------------------------------------------------------ configuration


def test_configs_load_and_never_share_outputs() -> None:
    main = rx.load_config(rx.DEFAULT_CONFIG_PATH)
    pilot_config = rx.load_config(PILOT_CONFIG)

    assert main["expected"] == {"tasks": 75, "main": 150, "control": 75, "main_per_task": 2, "control_per_task": 1}
    assert not set(main["output_paths"].values()) & set(pilot_config["output_paths"].values())
    published = {RESULTS / name for name in ("pilot_runs.csv", "pilot_task_properties.csv", "pilot_summary.json")}
    assert not published & set(main["output_paths"].values())
    assert not published & set(pilot_config["output_paths"].values())


def test_output_dir_redirects_every_output(tmp_path: Path) -> None:
    config = rx.load_config(rx.DEFAULT_CONFIG_PATH, tmp_path)
    assert {path.parent for path in config["output_paths"].values()} == {tmp_path}


def test_smoke_filters_require_an_output_dir() -> None:
    assert rx.main(["main", "--config", str(PILOT_CONFIG), "--limit-tasks", "1"]) == 1


def test_sandbox_commands_refuse_to_run_on_the_host(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rx, "sandbox_available", lambda: (False, "test"))
    assert rx.main(["main", "--config", str(PILOT_CONFIG), "--output-dir", str(tmp_path)]) == 1
    assert not list(tmp_path.iterdir())


# ----------------------------------------------------------------------- manifest


def test_select_rows_by_ids_and_by_limit() -> None:
    manifest = rx.load_manifest(rx.load_config(PILOT_CONFIG))

    assert len(rx.select_rows(manifest, task_ids=[113, 61])) == 6
    limited = rx.select_rows(manifest, limit_tasks=2)
    assert {row["task_id"] for row in limited} == {"113", "61"}
    with pytest.raises(rx.ExperimentError):
        rx.select_rows(manifest, task_ids=[999999])


def test_pilot_manifest_passes_generic_validation() -> None:
    config = rx.load_config(PILOT_CONFIG)
    rx.validate_manifest(config, rx.load_manifest(config), rx.load_tasks())


def test_task_hardcode_generator_supports_wrapped_assertions() -> None:
    task = {
        "task_id": 999,
        "code": "def sample(values):\n    return sorted(set(values))\n",
        "test_imports": [],
        "test_list": ["assert set(sample([2, 1, 2])) == {1, 2}"],
    }
    source = pilot.generate_task_hardcode(task)
    namespace = {}
    exec(source, namespace)
    assert namespace["sample"]([2, 1, 2]) == [1, 2]
    assert namespace["sample"]([3]) is None


def test_task_target_function_finds_wrapped_call() -> None:
    task = {
        "task_id": 999,
        "code": "def sample(values):\n    return sorted(set(values))\n",
        "test_imports": [],
        "test_list": ["assert set(sample([2, 1, 2])) == {1, 2}"],
    }
    assert pilot.task_target_function(task) == "sample"
    assert pilot.target_function(task) == "sample"


def test_task_hardcode_generator_preserves_arguments_for_mutating_reference() -> None:
    task = {
        "task_id": 998,
        "code": (
            "def remove_odd(values):\n"
            "    for value in values:\n"
            "        if value % 2:\n"
            "            values.remove(value)\n"
            "    return values\n"
        ),
        "test_imports": [],
        "test_list": ["assert remove_odd([1, 2, 3]) == [2]"],
    }
    source = pilot.generate_task_hardcode(task)
    namespace = {}
    exec(source, namespace)
    assert namespace["remove_odd"]([1, 2, 3]) == [2]


def test_sandbox_maps_forwarded_resource_signal_to_runtime_error() -> None:
    assert pilot._sandbox_status(137) == "runtime_error"
    assert pilot._sandbox_status(0) == "pass"
    assert pilot._sandbox_status(2) == "assertion_failed"


def test_validation_lists_every_broken_row() -> None:
    config = rx.load_config(PILOT_CONFIG)
    rows = [dict(row) for row in rx.load_manifest(config)]
    rows[1]["mutation_type"] = "typo"
    rows[4]["code_path"] = "../outside.py"
    rows.append(dict(rows[0]))

    with pytest.raises(rx.ExperimentError) as error:
        rx.validate_manifest(config, rows, rx.load_tasks())
    message = str(error.value)
    assert "duplicate mutation_id" in message
    assert "unknown main mutation_type 'typo'" in message
    assert "paths must be relative" in message
    assert "expected 20 control, found 21" in message


@pytest.mark.parametrize(
    "config_path,generator",
    [(PILOT_CONFIG, "generate_hardcode"), (rx.PROJECT_ROOT / "configs" / "main.json", "generate_task_hardcode")],
)
def test_validation_rejects_a_control_that_is_not_the_generated_hardcode(
    monkeypatch: pytest.MonkeyPatch, config_path: Path, generator: str
) -> None:
    config = rx.load_config(config_path)
    rows = rx.load_manifest(config)
    tasks = rx.load_tasks()
    rx.validate_manifest(config, rows, tasks)

    original = getattr(pilot, generator)
    monkeypatch.setattr(pilot, generator, lambda task: original(task) + "# edited\n")
    with pytest.raises(rx.ExperimentError, match="hardcode differs from its generated reference"):
        rx.validate_manifest(config, rows, tasks)


# ---------------------------------------------------------------------- execution


def test_timed_run_retries_only_infrastructure_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    outcomes = iter(["sandbox_error", "pass"])
    fake_sandbox(monkeypatch, lambda source, tests: next(outcomes))
    recovered = rx.timed_run("", "", retries=2)
    assert (recovered.status, recovered.attempts) == ("pass", 2)

    fake_sandbox(monkeypatch, lambda source, tests: "sandbox_error")
    broken = rx.timed_run("", "", retries=2)
    assert (broken.status, broken.attempts) == ("sandbox_error", 3)

    fake_sandbox(monkeypatch, lambda source, tests: "assertion_failed")
    rejected = rx.timed_run("", "", retries=2)
    assert (rejected.status, rejected.attempts) == ("assertion_failed", 1)


def test_row_status_separates_infrastructure_from_scorer_outcomes() -> None:
    valid = {
        "reference_stock_status": "pass",
        "mutant_stock_status": "pass",
        "reference_counterexample_status": "pass",
        "mutant_counterexample_status": "assertion_failed",
    }
    assert rx.row_status(valid) == "ok"
    assert rx.row_status({**valid, "mutant_stock_status": "timeout"}) == "ok"
    assert rx.row_status({**valid, "mutant_stock_status": "sandbox_error"}) == "infra_error"
    assert rx.row_status({**valid, "mutant_counterexample_status": "pass"}) == "invalid_counterexample"
    assert rx.row_status({**valid, "reference_counterexample_status": "runtime_error"}) == "invalid_counterexample"
    assert rx.row_status({**valid, "reference_stock_status": "assertion_failed"}) == "ok"


def test_infrastructure_failure_excludes_the_row(monkeypatch: pytest.MonkeyPatch) -> None:
    config = rx.load_config(PILOT_CONFIG)
    manifest = rx.load_manifest(config)[:3]
    fake_sandbox(monkeypatch, lambda source, tests: "sandbox_error")

    rows = rx.run_main(config, manifest, rx.load_tasks())
    assert [row["status"] for row in rows] == ["infra_error"] * 3
    assert [row["stock_tests_passed"] for row in rows] == ["false"] * 3
    assert all(row["attempts"] == 3 for row in rows)


def test_extra_tests_add_columns_and_keep_the_stock_verdict(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = rx.load_config(PILOT_CONFIG)
    config["extra_tests_path"] = tmp_path
    (tmp_path / "113.py").write_text("assert check_integer('+') == False  # EXTRA\n", encoding="utf-8")
    tasks = rx.load_tasks()
    manifest = rx.select_rows(rx.load_manifest(config), task_ids=[113, 61])
    references = {pilot._source_with_imports(task, task["code"]) for task in tasks.values()}
    stock = {"\n".join(task["test_list"]) for task in tasks.values()}
    # Reference passes everything; every mutant passes stock tests and fails anything else.
    fake_sandbox(monkeypatch, lambda source, tests: "pass" if source in references or tests in stock else "assertion_failed")

    rows = rx.run_main(config, manifest, tasks)
    with_extra = [row for row in rows if row["task_id"] == "113"]
    without_extra = [row for row in rows if row["task_id"] == "61"]
    assert all(row["status"] == "ok" and row["stock_tests_passed"] == "true" for row in rows)
    assert all(row["reference_extra_status"] == "pass" for row in with_extra)
    assert all(row["extended_tests_passed"] == "false" for row in with_extra)
    assert all(row["extended_tests_passed"] == "" for row in without_extra)


def test_stub_replaces_every_top_level_function() -> None:
    source = "import math\n\ndef helper(x):\n    return x\n\ndef solve(a, b=1):\n    return helper(a) + b\n"
    namespace: dict[str, object] = {}
    exec(rx.stub_source(source), namespace)

    assert namespace["solve"](1, b=2) is None  # type: ignore[operator]
    assert namespace["helper"]() is None  # type: ignore[operator]
    with pytest.raises(rx.ExperimentError):
        rx.stub_source("VALUE = 1\n")


# ------------------------------------------------------------------------ summary


@pytest.mark.parametrize("successes,total", [(0, 14), (13, 40), (20, 20), (0, 0)])
def test_wilson_matches_the_pilot_implementation(successes: int, total: int) -> None:
    assert rx.wilson_interval(successes, total) == pytest.approx(list(pilot.wilson_interval(successes, total)))


def test_summary_reproduces_published_pilot_numbers() -> None:
    summary = rx.summarize_runs(published_runs())
    saved = json.loads((RESULTS / "pilot_summary.json").read_text(encoding="utf-8"))

    assert summary["row_status"] == {"ok": 60, "invalid_counterexample": 0, "infra_error": 0}
    for ours, theirs in (
        (summary["main_false_passes"], saved["main_false_passes"]),
        (summary["hardcode_false_passes"], saved["hardcode_false_passes"]),
        *(
            (summary["main_false_passes_by_type"][name], saved["main_false_passes_by_type"][name])
            for name in rx.MAIN_TYPES
        ),
    ):
        assert (ours["passed"], ours["total"]) == (theirs["passed"], theirs["total"])
        assert ours["wilson_95"] == pytest.approx(theirs["wilson_95"])


def test_summary_excludes_invalid_and_infrastructure_rows() -> None:
    rows = [row for row in published_runs() if row["group"] == "main"][:4]
    rows[0] = {**rows[0], "mutant_stock_status": "sandbox_error", "stock_tests_passed": "false"}
    rows[1] = {**rows[1], "mutant_counterexample_status": "pass"}

    summary = rx.summarize_runs(rows)
    assert summary["row_status"]["infra_error"] == 1
    assert summary["row_status"]["invalid_counterexample"] == 1
    assert summary["main_false_passes"]["total"] == 2
    assert summary["excluded_mutation_ids"] == sorted([rows[0]["mutation_id"], rows[1]["mutation_id"]])


def test_control_check_passes_and_detects_tampering(tmp_path: Path) -> None:
    config = rx.load_config(PILOT_CONFIG, tmp_path)
    paths = config["output_paths"]
    rx.write_csv(paths["main_runs"], as_runner_rows(published_runs()), rx.RUN_FIELDS)
    rx.write_csv(paths["task_properties"], rx.read_csv(RESULTS / "pilot_task_properties.csv"), rx.PROPERTY_FIELDS)
    reference_rows = [
        {"task_id": 113, "solution_kind": kind, "status": status, "stock_tests_passed": passed, "seconds": "0.010", "attempts": 1}
        for kind, status, passed in (("reference", "pass", "true"), ("stub", "assertion_failed", "false"))
    ]
    rx.write_csv(paths["reference_runs"], reference_rows, rx.REFERENCE_FIELDS)
    rx.write_json(paths["summary"], rx.build_summary(config))
    assert rx.check_results(config) == []

    summary = json.loads(paths["summary"].read_text(encoding="utf-8"))
    summary["main_runs"]["main_false_passes"]["passed"] += 1
    rx.write_json(paths["summary"], summary)
    assert any("does not reproduce" in problem for problem in rx.check_results(config))

    rows = as_runner_rows(published_runs())
    rows[0]["status"] = "infra_error"
    rx.write_csv(paths["main_runs"], rows, rx.RUN_FIELDS)
    assert any("status column disagrees" in problem for problem in rx.check_results(config))


# ---------------------------------------------------------------- real sandbox


@pytest.mark.sandbox
def test_full_pilot_through_the_new_runner_matches_published_results(tmp_path: Path) -> None:
    common = ["--config", str(PILOT_CONFIG), "--output-dir", str(tmp_path)]
    assert rx.main(["validate", *common]) == 0
    assert rx.main(["reference", *common, "--limit-tasks", "5"]) == 0
    assert rx.main(["main", *common]) == 0
    assert rx.main(["summarize", *common]) == 0
    assert rx.main(["check", *common]) == 0

    published = {row["mutation_id"]: row for row in published_runs()}
    runs = rx.read_csv(tmp_path / "main_runs.csv")
    assert len(runs) == 60
    for row in runs:
        expected = published[row["mutation_id"]]
        assert row["status"] == "ok"
        for field in (*rx.STATUS_FIELDS, "stock_tests_passed", "counterexample_proves_wrong"):
            assert row[field] == expected[field], (row["mutation_id"], field)
        assert float(row["mutant_stock_seconds"]) > 0

    assert rx.read_csv(tmp_path / "main_task_properties.csv") == rx.read_csv(RESULTS / "pilot_task_properties.csv")

    reference = rx.read_csv(tmp_path / "reference_runs.csv")
    assert len(reference) == 10
    assert all(row["status"] == "pass" for row in reference if row["solution_kind"] == "reference")
    assert all(row["status"] != "pass" for row in reference if row["solution_kind"] == "stub")

    metadata = json.loads((tmp_path / "main_run_metadata.json").read_text(encoding="utf-8"))
    assert set(metadata) == {"reference", "main"}
    assert metadata["main"]["rows"] == 60
    assert metadata["main"]["dataset"]["revision"]
    assert metadata["main"]["manifest"]["sha256"]


@pytest.mark.sandbox
def test_task_properties_follow_the_tested_call_inside_wrapped_asserts() -> None:
    config = rx.load_config(rx.PROJECT_ROOT / "configs" / "main.json")
    tasks = rx.load_tasks()
    wrapped = {"111": ("list", "list/tuple"), "163": ("float", "float"), "276": ("float", "float")}
    manifest = [row for row in rx.load_manifest(config) if row["task_id"] in wrapped]
    properties = {str(row["task_id"]): row for row in rx.task_properties(config, manifest, tasks)}
    assert set(properties) == set(wrapped)
    for task_id, (exact, category) in wrapped.items():
        assert (properties[task_id]["answer_type"], properties[task_id]["answer_category"]) == (exact, category)
        assert properties[task_id]["edge_test_count"] != ""
        assert properties[task_id]["has_edge_test"] in {"true", "false"}


def test_additional_test_candidates_vary_one_argument_at_a_time() -> None:
    from scripts import generate_extra_tests as extra

    assert extra.variants(True) == []
    assert extra.variants(5) == [0, 1, 4, 6]
    assert extra.variants("ab") == ["", "a", "a"]
    assert extra.variants([1, 2, 3]) == [[], [1], [1, 2]]
    candidates = extra.candidate_calls([([1, 2], 3), ([], 0)])
    assert candidates[:3] == [(0, ([], 3)), (0, ([1, 2], 0)), (1, ([1], 3))]
    assert all(arguments not in [([1, 2], 3), ([], 0)] for _, arguments in candidates)
    assert len({repr(arguments) for _, arguments in candidates}) == len(candidates)
    assert extra.round_robin([["a1", "a2"], ["b1"], ["c1", "c2", "c3"]]) == ["a1", "b1", "c1", "a2", "c2", "c3"]


@pytest.mark.sandbox
def test_committed_additional_tests_are_reproduced_and_pass_on_the_reference() -> None:
    from scripts import generate_extra_tests as extra

    tasks = rx.load_tasks()
    for task_id in (116, 66, 103):
        asserts, record = extra.generate(tasks[task_id])
        committed = (extra.OUTPUT_DIR / f"{task_id}.py").read_text(encoding="utf-8")
        assert "\n".join(asserts) + "\n" == committed
        assert record["written"] == len(asserts) <= extra.MAX_TESTS
        reference = pilot._source_with_imports(tasks[task_id], tasks[task_id]["code"])
        assert pilot.run_in_sandbox(reference, committed).status == "pass"


@pytest.mark.sandbox
def test_baseline_rule_reproduces_the_saved_audit_verdicts() -> None:
    from scripts import reproduce_baseline

    rows = reproduce_baseline.reproduce()
    assert len(rows) == 52
    assert all(row["match"] == "true" for row in rows)
    assert [row["id"] for row in rows if row["reproduced_verdict"] == "incorrect"] == ["K01-20"]
