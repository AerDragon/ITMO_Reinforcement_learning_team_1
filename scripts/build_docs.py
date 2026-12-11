#!/usr/bin/env python3
"""Build the report and slide PDFs and the figures they use.

Figures are drawn from the saved metrics in artifacts/results/, so they never
carry hand-typed numbers. The PDFs are printed from docs/report.md and
docs/presentation.html and need two tools on the host: pandoc and a
Chromium-based browser (set CHROME to its executable if it is not found).

    python scripts/build_docs.py            # figures and both PDFs
    python scripts/build_docs.py --figures  # figures only, no external tools
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RESULTS_ROOT = PROJECT_ROOT / "artifacts" / "results"
FIGURES_ROOT = PROJECT_ROOT / "artifacts" / "figures"
DOCS_ROOT = PROJECT_ROOT / "docs"

TYPE_NAMES = {
    "boundary_shift": "Сдвиг границы",
    "operator_replacement": "Замена оператора",
    "edge_case_omission": "Пропуск краевого случая",
}
# One hue, two steps: the lighter one is the stock tests, the darker one the extended set.
LIGHT_STEP = "#84b9f3"
DARK_STEP = "#1b64be"
TEXT_PRIMARY = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e4e4e4"
FONT = "'PT Sans', 'Helvetica Neue', Arial, sans-serif"

CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome",
    "chromium",
    "chromium-browser",
)

REPORT_CSS = """
@page { size: A4; margin: 16mm 18mm 17mm 18mm;
        @bottom-center { content: counter(page); font: 8.5pt 'PT Sans', Arial, sans-serif; color: #666; } }
html { font: 10.2pt/1.33 'PT Serif', Georgia, serif; color: #191919; }
body { margin: 0; hyphens: auto; text-align: justify; }
h1 { font: 700 16pt/1.2 'PT Sans', Arial, sans-serif; margin: 0 0 3pt; text-align: left; hyphens: manual; }
h2 { font: 700 11.6pt/1.25 'PT Sans', Arial, sans-serif; margin: 11pt 0 3pt; break-after: avoid; text-align: left; }
p { margin: 0 0 5pt; orphans: 2; widows: 2; }
h1 + p { font: 9.2pt/1.35 'PT Sans', Arial, sans-serif; color: #444; text-align: left; margin-bottom: 8pt; }
ul, ol { margin: 0 0 5pt; padding-left: 15pt; }
li { margin-bottom: 1.5pt; }
code { font: 8.6pt 'PT Mono', Menlo, monospace; hyphens: none; }
pre { margin: 4pt 0 6pt; padding: 5pt 7pt; background: #f4f6f8; border-radius: 3pt; break-inside: avoid; text-align: left; }
pre code { font-size: 8.3pt; line-height: 1.3; }
table { border-collapse: collapse; width: 100%; margin: 3pt 0 8pt; break-inside: avoid;
        font: 8.9pt/1.25 'PT Sans', Arial, sans-serif; text-align: left; hyphens: manual; }
th { font-weight: 700; border-bottom: 0.8pt solid #191919; padding: 2.5pt 5pt; vertical-align: bottom; }
td { border-bottom: 0.4pt solid #cfcfcf; padding: 2.2pt 5pt; vertical-align: top; }
th:first-child, td:first-child { padding-left: 0; }
figure { margin: 4pt 0 7pt; break-inside: avoid; text-align: center; }
figure img { width: 88%; }
figcaption { font: 8.9pt/1.3 'PT Sans', Arial, sans-serif; color: #444; text-align: left; margin-top: 2pt; }
strong { font-weight: 700; }
"""


def load(name: str) -> dict:
    return json.loads((RESULTS_ROOT / name).read_text(encoding="utf-8"))


def percent(value: float) -> str:
    return f"{value * 100:.1f}".replace(".", ",") + "%"


def interval_chart(rows: list[dict], series: list[str]) -> str:
    """Rates with 95% Wilson intervals, one line per series inside every row.

    Each row is {"label", "strong", "gap", "points"}; a point is a saved rate
    object with count, n, value and wilson_95.
    """
    colors = [DARK_STEP] if len(series) == 1 else [LIGHT_STEP, DARK_STEP]
    width, label_right, plot_left, plot_right = 600, 200, 214, 430
    row_height = 30 if len(series) == 1 else 46
    top = 16 if len(series) == 1 else 44
    spread = 0 if len(series) == 1 else 9

    def x_of(value: float) -> float:
        return plot_left + (plot_right - plot_left) * value

    centers, y = [], top
    for row in rows:
        y += 14 if row.get("gap") else 0
        centers.append(y + row_height / 2)
        y += row_height
    plot_bottom = y + 2
    height = plot_bottom + 30

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height:.0f}" '
        f'width="{width}" height="{height:.0f}" font-family="{FONT}" font-size="14.5">',
        f'<rect width="{width}" height="{height:.0f}" fill="#ffffff"/>',
    ]
    if len(series) > 1:
        x = plot_left
        for name, color in zip(series, colors):
            out.append(f'<circle cx="{x + 6}" cy="20" r="5.5" fill="{color}"/>')
            out.append(f'<text x="{x + 17}" y="24.5" fill="{TEXT_PRIMARY}">{escape(name)}</text>')
            x += 160
    for tick in (0, 0.25, 0.5, 0.75, 1):
        out.append(
            f'<line x1="{x_of(tick):.1f}" x2="{x_of(tick):.1f}" y1="{top - 4}" y2="{plot_bottom}" '
            f'stroke="{GRID}" stroke-width="1"/>'
        )
        out.append(
            f'<text x="{x_of(tick):.1f}" y="{plot_bottom + 17}" text-anchor="middle" font-size="12.5" '
            f'fill="{TEXT_SECONDARY}">{int(tick * 100)}%</text>'
        )
    for row, center in zip(rows, centers):
        weight = ' font-weight="700"' if row.get("strong") else ""
        out.append(
            f'<text x="{label_right}" y="{center + 4.5:.1f}" text-anchor="end" fill="{TEXT_PRIMARY}"{weight}>'
            f"{escape(row['label'])}</text>"
        )
        for index, (point, color) in enumerate(zip(row["points"], colors)):
            line_y = center + (index * 2 - (len(series) - 1)) * spread
            low, high = point["wilson_95"]
            out.append(
                f'<path d="M{x_of(low):.1f} {line_y:.1f}H{x_of(high):.1f}M{x_of(low):.1f} {line_y - 4:.1f}v8'
                f'M{x_of(high):.1f} {line_y - 4:.1f}v8" stroke="{color}" stroke-width="2" fill="none"/>'
            )
            out.append(
                f'<circle cx="{x_of(point["value"]):.1f}" cy="{line_y:.1f}" r="5.5" fill="{color}" '
                f'stroke="#ffffff" stroke-width="2"/>'
            )
            out.append(
                f'<text x="{plot_right + 18}" y="{line_y + 4.5:.1f}" fill="{TEXT_PRIMARY}"{weight}>'
                f'{point["count"]} из {point["n"]}</text>'
            )
            out.append(
                f'<text x="{width - 4}" y="{line_y + 4.5:.1f}" text-anchor="end" fill="{TEXT_SECONDARY}">'
                f'{percent(point["value"])}</text>'
            )
    out.append("</svg>")
    return "\n".join(out) + "\n"


def build_figures() -> list[Path]:
    main = load("main_metrics.json")
    improvement = load("improvement_metrics.json")
    by_type = main["groups"]["mutation_type"]

    stock_rows = [{"label": "Все основные мутанты", "strong": True, "points": [main["main_false_passes"]]}]
    stock_rows += [{"label": TYPE_NAMES[key], "points": [by_type[key]]} for key in TYPE_NAMES]
    stock_rows.append({"label": "Hardcode (контроль)", "gap": True, "points": [main["hardcode_false_passes"]]})

    def pair(block: dict) -> list[dict]:
        return [block["before"], block["after"]]

    paired_rows = [
        {"label": "Все основные мутанты", "strong": True, "points": pair(improvement["main_false_passes"])}
    ]
    paired_rows += [
        {"label": TYPE_NAMES[key], "points": pair(improvement["main_false_passes_by_type"][key])}
        for key in TYPE_NAMES
    ]
    paired_rows.append(
        {"label": "Hardcode (контроль)", "gap": True, "points": pair(improvement["hardcode_false_passes"])}
    )

    FIGURES_ROOT.mkdir(parents=True, exist_ok=True)
    written = []
    for name, svg in (
        ("false_passes_stock_tests.svg", interval_chart(stock_rows, ["Штатные тесты"])),
        (
            "false_passes_before_after.svg",
            interval_chart(paired_rows, ["Штатные тесты", "Штатные и дополнительные"]),
        ),
    ):
        path = FIGURES_ROOT / name
        path.write_text(svg, encoding="utf-8")
        written.append(path)
    return written


def find_chrome() -> str:
    for candidate in (os.environ.get("CHROME"), *CHROME_CANDIDATES):
        if not candidate:
            continue
        resolved = candidate if Path(candidate).is_file() else shutil.which(candidate)
        if resolved:
            return resolved
    raise SystemExit("No Chromium-based browser found; set CHROME to its executable.")


def print_pdf(chrome: str, html_path: Path, pdf_path: Path) -> None:
    with tempfile.TemporaryDirectory() as profile:
        subprocess.run(
            [
                chrome,
                "--headless=new",
                "--disable-gpu",
                "--no-pdf-header-footer",
                f"--user-data-dir={profile}",
                f"--print-to-pdf={pdf_path}",
                html_path.as_uri(),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=120,
        )


def build_report(chrome: str) -> Path:
    if not shutil.which("pandoc"):
        raise SystemExit("pandoc is required to build the report.")
    source = DOCS_ROOT / "report.md"
    body = subprocess.run(
        ["pandoc", "--from", "markdown-smart", "--to", "html5", str(source)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    page = (
        '<!DOCTYPE html>\n<html lang="ru"><head><meta charset="utf-8">'
        f"<title>Отчёт К01</title><style>{REPORT_CSS}</style></head><body>\n{body}</body></html>\n"
    )
    # The page sits next to report.md so that relative figure paths resolve.
    html_path = DOCS_ROOT / ".report.build.html"
    html_path.write_text(page, encoding="utf-8")
    try:
        print_pdf(chrome, html_path, DOCS_ROOT / "report.pdf")
    finally:
        html_path.unlink()
    return DOCS_ROOT / "report.pdf"


def build_presentation(chrome: str) -> Path:
    print_pdf(chrome, DOCS_ROOT / "presentation.html", DOCS_ROOT / "presentation.pdf")
    return DOCS_ROOT / "presentation.pdf"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--figures", action="store_true", help="draw the figures only")
    args = parser.parse_args(argv)

    written = build_figures()
    if not args.figures:
        chrome = find_chrome()
        written += [build_report(chrome), build_presentation(chrome)]
    for path in written:
        print(path.relative_to(PROJECT_ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
