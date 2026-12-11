import csv
import json

import pytest

from scripts.analyze_results import RESULTS_ROOT, MutationRun, analyze_main, analyze_pilot, cluster_bootstrap, main


def pilot_rows():
    with (RESULTS_ROOT / "pilot_runs.csv").open(newline="") as stream:
        return list(csv.DictReader(stream))


def save_runs(tmp_path, rows):
    path = tmp_path / "runs.csv"
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_pilot_reproduces_saved_rates_and_separate_outputs(tmp_path):
    assert main(["--output-dir", str(tmp_path)]) == 0
    report = json.loads((tmp_path / "pilot_metrics.json").read_text())
    pilot = json.loads((RESULTS_ROOT / "pilot_summary.json").read_text())
    for metric in ("main_false_passes", "hardcode_false_passes"):
        assert report[metric]["count"] == pilot[metric]["passed"]
        assert report[metric]["n"] == pilot[metric]["total"]
        assert report[metric]["wilson_95"] == pytest.approx(pilot[metric]["wilson_95"])
    for kind, metric in pilot["main_false_passes_by_type"].items():
        group = report["groups"]["mutation_type"][kind]
        assert (group["count"], group["n"]) == (metric["passed"], metric["total"])
    assert report["reference_false_rejections"]["n"] == 20
    assert report["reference_false_rejections"]["count"] == 0
    assert report["criterion"]["applicable"] is False
    assert report["criterion"]["met"] is None
    assert report["main_false_passes"]["task_bootstrap"]["tasks"] == 20
    assert report["groups"]["has_edge_test"]["true"]["small_group"] is True
    assert {file.name for file in tmp_path.iterdir()} == {"pilot_metrics.json", "pilot_group_metrics.csv"}


def test_invalid_and_infrastructure_rows_are_excluded_but_candidate_timeout_is_counted(tmp_path):
    rows = {row["group"]: row for row in pilot_rows() if row["task_id"] == "113"}
    excluded = dict(rows["main"], mutation_id="infra", mutant_stock_status="sandbox_error", stock_tests_passed="false")
    invalid = dict(rows["main"], mutation_id="invalid", mutant_counterexample_status="pass",
                   counterexample_proves_wrong="false", mutant_counterexample_failure="pass")
    validation_error = dict(rows["main"], mutation_id="validation_error", mutant_counterexample_status="sandbox_error",
                            counterexample_proves_wrong="true", mutant_counterexample_failure="sandbox_error")
    timeout = dict(rows["main"], mutation_id="timeout", mutant_stock_status="timeout", stock_tests_passed="false")
    path = save_runs(tmp_path, [excluded, invalid, validation_error, timeout, rows["control"]])
    report = analyze_pilot(path, RESULTS_ROOT / "pilot_task_properties.csv")
    assert report["main_false_passes"]["n"] == 1
    assert report["main_false_passes"]["count"] == 0
    assert report["sample"]["excluded_mutations"] == 3
    assert set(report["excluded_mutations"]) == {"infra", "invalid", "validation_error"}
    assert report["groups"]["has_edge_test"]["false"]["value"] is None
    assert report["groups"]["has_edge_test"]["false"]["wilson_95"] is None


def test_task_bootstrap_keeps_all_mutations_in_each_resampled_task():
    runs = [MutationRun(task, "main", "boundary_shift", accepted)
            for task, accepted in ((101, True), (101, False), (102, True), (102, False))]
    result = cluster_bootstrap(runs)
    assert result == cluster_bootstrap(list(reversed(runs)))
    assert result["interval_95"] == [0.5, 0.5]
    assert (result["seed"], result["resamples"]) == (42, 10_000)


def test_analysis_rejects_bad_joins_and_contradictory_flags(tmp_path):
    row = pilot_rows()[0]
    props = RESULTS_ROOT / "pilot_task_properties.csv"
    path = save_runs(tmp_path, [dict(row, task_id="99999")])
    with pytest.raises(ValueError, match="mismatched task properties"):
        analyze_pilot(path, props)
    path = save_runs(tmp_path, [dict(row, stock_tests_passed="false")])
    with pytest.raises(ValueError, match="contradictory flags"):
        analyze_pilot(path, props)
    path = save_runs(tmp_path, [row, row])
    with pytest.raises(ValueError, match="duplicate mutation ID"):
        analyze_pilot(path, props)


def test_main_analysis_uses_full_reference_run():
    example = RESULTS_ROOT / "runner_example"
    report = analyze_main(example / "main_runs.csv", example / "main_task_properties.csv",
                          example / "reference_runs.csv", example / "main_run_metadata.json")
    assert (report["main_false_passes"]["count"], report["main_false_passes"]["n"]) == (13, 40)
    assert (report["reference_false_rejections"]["count"], report["reference_false_rejections"]["n"]) == (0, 257)
    assert (report["stub_acceptances"]["count"], report["stub_acceptances"]["n"]) == (0, 257)
    assert report["criterion"]["applicable"] is False


def test_main_analysis_counts_false_rejections_of_validated_alternatives(tmp_path):
    example = RESULTS_ROOT / "runner_example"
    fields = ["task_id", "function_name", "independent_status", "reference_stock_status",
              "alternative_stock_status", "false_rejection", "seconds"]
    rows = [
        ["1", "f", "pass", "pass", "pass", "false", "0.1"],
        ["2", "f", "pass", "pass", "assertion_failed", "true", "0.1"],
        ["3", "f", "assertion_failed", "pass", "not_run", "false", ""],
    ]
    path = tmp_path / "alternatives.csv"
    path.write_text("\n".join(",".join(row) for row in [fields, *rows]) + "\n")
    arguments = (example / "main_runs.csv", example / "main_task_properties.csv",
                 example / "reference_runs.csv", example / "main_run_metadata.json")
    result = analyze_main(*arguments, path)["alternative_false_rejections"]
    assert (result["count"], result["n"], result["alternatives"], result["rejected_task_ids"]) == (1, 2, 3, [2])
    assert result["small_group"] is True

    path.write_text("\n".join(",".join(row) for row in [fields, rows[0][:5] + ["true", "0.1"]]) + "\n")
    with pytest.raises(ValueError, match="contradictory flags"):
        analyze_main(*arguments, path)


def test_preliminary_output_cannot_be_mistaken_for_final(tmp_path):
    example = RESULTS_ROOT / "runner_example"
    main(["--experiment", "preliminary", "--runs", str(example / "main_runs.csv"),
          "--task-properties", str(example / "main_task_properties.csv"),
          "--reference-runs", str(example / "reference_runs.csv"),
          "--metadata", str(example / "main_run_metadata.json"), "--output-dir", str(tmp_path)])
    report = json.loads((tmp_path / "preliminary_metrics.json").read_text())
    assert report["experiment"] == "preliminary"
    assert report["criterion"]["applicable"] is False
    assert report["criterion"]["met"] is None
    assert not (tmp_path / "main_metrics.json").exists()


def test_unknown_edge_property_has_its_own_group(tmp_path):
    properties = RESULTS_ROOT / "pilot_task_properties.csv"
    with properties.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    rows[0]["edge_test_count"] = ""
    rows[0]["has_edge_test"] = ""
    path = tmp_path / "properties.csv"
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    report = analyze_pilot(RESULTS_ROOT / "pilot_runs.csv", path)
    assert report["groups"]["has_edge_test"]["unknown"]["n"] == 2
    assert sum(group["n"] for group in report["groups"]["has_edge_test"].values()) == 40
