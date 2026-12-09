import csv
import json

import pytest

from scripts.analyze_audit import agreement, comparison, main


def test_saved_audit_reproduces_comparison(tmp_path):
    assert main(["--output-dir", str(tmp_path)]) == 0
    report = json.loads((tmp_path / "audit_metrics.json").read_text())
    assert report["sample"]["objects"] == 52
    assert report["sample"]["annotations"] == 112
    assert len(report["sample"]["annotators"]) == 4
    assert report["human_agreement"]["pairwise_agreement"]["pairs"] == 120

    core = report["comparisons"]["core"]
    assert (core["objects"], core["included"], core["excluded"]) == (20, 16, 4)
    assert core["scorer"]["accuracy"]["count"] == 6
    assert core["baseline"]["accuracy"]["count"] == 7
    assert core["scorer"]["recall"]["n"] == 9
    assert core["scorer"]["recall"]["count"] == 0
    assert report["comparisons"]["second"]["objects"] == 32

    with (tmp_path / "audit_human_labels.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    excluded = [row for row in rows if row["group"] == "core" and not row["human_label"]]
    assert [row["id"] for row in excluded] == core["excluded_ids"]
    assert any(int(row["unsure"]) > 0 for row in excluded)
    assert all(max(int(row["correct"]), int(row["incorrect"])) <= 2 for row in excluded)


def test_undefined_metrics_have_a_reason():
    metrics = comparison({"a": "incorrect"}, {"a": "correct"})
    assert metrics["precision"]["value"] is None
    assert metrics["precision"]["wilson_95"] is None
    assert metrics["precision"]["undefined_reason"]
    assert metrics["recall"]["value"] == 0
    assert metrics["f1"]["value"] == 0

    alpha = agreement([(0, 0, 4)])["krippendorff_alpha_nominal"]
    assert alpha["value"] is None
    assert alpha["undefined_reason"] == "no expected disagreement"
    assert alpha["object_bootstrap"]["defined_resamples"] == 0


def test_nominal_agreement_accounts_for_unsure_and_finite_sample():
    result = agreement([(2, 0, 2), (0, 0, 4)])
    assert result["pairwise_agreement"]["value"] == pytest.approx(2 / 3)
    assert result["krippendorff_alpha_nominal"]["value"] == pytest.approx(2 / 9)


def test_audit_rejects_mismatched_ids(tmp_path, capsys):
    baseline = tmp_path / "baseline.csv"
    baseline.write_text("id,verdict\nunknown,correct\n")
    with pytest.raises(SystemExit) as exc:
        main(["--baseline", str(baseline), "--output-dir", str(tmp_path)])
    assert exc.value.code == 1
    assert "ID mismatch" in capsys.readouterr().err
    assert not (tmp_path / "audit_metrics.json").exists()
