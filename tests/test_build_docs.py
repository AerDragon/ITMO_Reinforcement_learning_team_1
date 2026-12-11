import json

from scripts import build_docs


def rate(count, n, low, high):
    return {"count": count, "n": n, "value": count / n, "wilson_95": [low, high]}


def test_interval_chart_draws_one_mark_and_one_count_per_point():
    rows = [
        {"label": "Первая", "strong": True, "points": [rate(3, 10, 0.1, 0.6), rate(1, 10, 0.02, 0.4)]},
        {"label": "Вторая", "gap": True, "points": [rate(5, 5, 0.57, 1.0), rate(0, 5, 0.0, 0.43)]},
    ]

    svg = build_docs.interval_chart(rows, ["До", "После"])

    assert svg.count("<circle") == 4 + 2  # four points and two legend marks
    for text in ("Первая", "Вторая", "До", "После", "3 из 10", "0 из 5", "30,0%", "100,0%"):
        assert text in svg


def test_committed_figures_match_the_saved_metrics(tmp_path, monkeypatch):
    committed = {
        name: (build_docs.FIGURES_ROOT / name).read_text(encoding="utf-8")
        for name in ("false_passes_stock_tests.svg", "false_passes_before_after.svg")
    }
    monkeypatch.setattr(build_docs, "FIGURES_ROOT", tmp_path)

    written = build_docs.build_figures()

    assert {path.name: path.read_text(encoding="utf-8") for path in written} == committed
    main = json.loads((build_docs.RESULTS_ROOT / "main_metrics.json").read_text(encoding="utf-8"))
    assert f"{main['main_false_passes']['count']} из {main['main_false_passes']['n']}" in committed[
        "false_passes_stock_tests.svg"
    ]
