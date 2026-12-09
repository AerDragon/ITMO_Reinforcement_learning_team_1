#!/usr/bin/env python3
"""Draw four SVG figures from saved MBPP analysis metrics."""

import argparse
import json
from io import StringIO
from pathlib import Path

from matplotlib import rc_context
from matplotlib.figure import Figure
from matplotlib.ticker import FixedLocator, PercentFormatter

if __package__:
    from .analysis_io import PROJECT_ROOT, RESULTS_ROOT
else:
    from analysis_io import PROJECT_ROOT, RESULTS_ROOT


GROUP_NAMES = {
    "boundary_shift": "Сдвиг границы",
    "operator_replacement": "Замена оператора",
    "edge_case_omission": "Пропуск краевого случая",
    "true": "Есть краевой тест",
    "false": "Нет краевого теста",
    "unknown": "Нет данных",
    "other": "Прочие типы",
    "mixed": "Смешанный тип",
}
ESTIMATE_COLOR = "#175e76"
BASELINE_COLOR = "#71549a"
TEXT_COLOR = "#25313b"


def rate_figure(path: Path, title: str, subtitle: str, rows: list[tuple[str, dict, str]]) -> None:
    with rc_context({"font.family": "DejaVu Sans", "svg.hashsalt": path.stem}):
        figure = Figure(figsize=(8, 1.72 + 0.39 * len(rows)), facecolor="white")
        figure.subplots_adjust(left=0.36, right=0.79, top=0.72, bottom=0.29)
        figure.text(0.055, 0.91, title, fontsize=15, color=TEXT_COLOR, weight="bold")
        figure.text(0.055, 0.82, subtitle, fontsize=9, color=TEXT_COLOR)
        axes = figure.add_subplot()
        axes.set_xlim(0, 1)
        axes.set_ylim(max(1, len(rows)) - 0.5, -0.5)
        axes.xaxis.set_major_locator(FixedLocator([0, 0.25, 0.5, 0.75, 1]))
        axes.xaxis.set_major_formatter(PercentFormatter(1))
        axes.set_yticks(range(len(rows)), [label for label, _, _ in rows])
        axes.tick_params(axis="both", length=0, pad=8, labelsize=9, labelcolor=TEXT_COLOR)
        axes.grid(axis="x", color="#dfe6ec", linewidth=0.8)
        for spine in axes.spines.values():
            spine.set_visible(False)
        if not rows:
            axes.text(0.5, 0, "Нет наблюдений", ha="center", va="center", color=TEXT_COLOR)

        for index, (_, metric, color) in enumerate(rows):
            value = metric["value"]
            interval = metric["wilson_95"]
            if interval is not None:
                axes.hlines(index, *interval, color=color, linewidth=1.5, zorder=2)
                axes.plot(interval, [index, index], "|", color=color, markersize=7, clip_on=False, zorder=2)
            if value is not None:
                axes.plot(value, index, "o", color=color, markersize=5, clip_on=False, zorder=3)
            annotation = "n=0" if value is None else f"{metric['count']}/{metric['n']}  ({value:.1%})"
            if metric.get("small_group"):
                annotation += " *"
            axes.text(1.035, index, annotation, transform=axes.get_yaxis_transform(),
                      va="center", fontsize=9, color=TEXT_COLOR)

        footnote = "Линии показывают 95% интервалы Уилсона."
        if any(metric.get("small_group") for _, metric, _ in rows):
            footnote += "  * Малая группа (n < 10)."
        figure.text(0.055, 0.07, footnote, fontsize=8, color=TEXT_COLOR)
        output = StringIO()
        figure.savefig(output, format="svg", metadata={"Date": None, "Title": title, "Description": subtitle})
        svg = "\n".join(line.rstrip() for line in output.getvalue().splitlines())
        path.write_text(svg + "\n", encoding="utf-8", newline="\n")


def plot(audit: dict, experiment: dict, output_dir: Path) -> None:
    core = audit["comparisons"]["core"]
    audit_rows = [
        (f"{name} · {source}", core[key][metric], color)
        for metric, name in (("accuracy", "Совпадение"), ("recall", "Выявление неверных"))
        for key, source, color in (("scorer", "оценщик", ESTIMATE_COLOR), ("baseline", "baseline", BASELINE_COLOR))
    ]
    titles = {
        "mutation_type": "Ложные пропуски по типу мутации",
        "has_edge_test": "Ложные пропуски и краевые тесты",
        "answer_category": "Ложные пропуски по типу ответа",
    }
    experiment_name = {"pilot": "Пилот", "preliminary": "Предварительный прогон", "main": "Основной эксперимент"}[experiment["experiment"]]
    output_dir.mkdir(parents=True, exist_ok=True)
    rate_figure(
        output_dir / "audit_scorer_vs_baseline.svg", "Оценщик и baseline на человеческой разметке",
        f"Общее ядро. Строгое большинство на {core['included']} из {core['objects']} объектов.", audit_rows,
    )
    for dimension, title in titles.items():
        rows = [
            (GROUP_NAMES.get(group, group), metric, ESTIMATE_COLOR)
            for group, metric in experiment["groups"][dimension].items()
        ]
        rate_figure(output_dir / f"false_passes_by_{dimension}.svg", title,
                    f"{experiment_name}. Доля принятых среди валидированных основных мутантов.", rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit-metrics", type=Path, default=RESULTS_ROOT / "audit_metrics.json")
    parser.add_argument("--experiment-metrics", type=Path, default=RESULTS_ROOT / "pilot_metrics.json")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args(argv)
    try:
        audit = json.loads(args.audit_metrics.read_text(encoding="utf-8"))
        experiment = json.loads(args.experiment_metrics.read_text(encoding="utf-8"))
        default_dir = PROJECT_ROOT / "artifacts" / "figures"
        if experiment["experiment"] in {"pilot", "preliminary"}:
            default_dir /= experiment["experiment"]
        plot(audit, experiment, args.output_dir or default_dir)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
