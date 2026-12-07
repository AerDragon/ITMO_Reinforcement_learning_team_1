from xml.etree import ElementTree

from scripts.plot_analysis import main


def test_plotting_uses_saved_metrics_and_is_reproducible(tmp_path):
    args = ["--output-dir", str(tmp_path)]
    main(args)
    files = {path.name: path.read_bytes() for path in tmp_path.glob("*.svg")}
    assert files.keys() == {
        "audit_scorer_vs_baseline.svg",
        "false_passes_by_mutation_type.svg",
        "false_passes_by_has_edge_test.svg",
        "false_passes_by_answer_category.svg",
    }
    for data in files.values():
        assert ElementTree.fromstring(data).tag == "{http://www.w3.org/2000/svg}svg"
    audit = files["audit_scorer_vs_baseline.svg"].decode()
    assert "6/16" in audit
    assert "7/16" in audit
    assert "0/9" in audit
    assert "Малая группа" in files["false_passes_by_has_edge_test.svg"].decode()

    main(args)
    assert files == {path.name: path.read_bytes() for path in tmp_path.glob("*.svg")}
