#!/usr/bin/env python3
"""Pre-submission checks: files, data format, reproducible metrics, deliverables.

Without flags nothing is executed in the sandbox: saved results are validated and
every metric is recomputed from them. `--rerun` additionally repeats the main run in
the sandbox and compares it with the saved one (needs bwrap; see README).
The outcome of every check is written to artifacts/results/submission_checks.json.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import analyze_audit, analyze_improvement, analyze_results, build_manifest  # noqa: E402
from scripts import run_experiment as rx  # noqa: E402


ROOT = rx.PROJECT_ROOT
RESULTS = ROOT / "artifacts" / "results"
OUTPUT = RESULTS / "submission_checks.json"
CONTROL_RUN_LIMIT_SECONDS = 600
REQUIRED_FILES = [
    "README.md", "Dockerfile", "requirements.txt",
    "configs/main.json", "configs/extended.json", "configs/pilot.json",
    "scripts/run_experiment.py", "scripts/analyze_results.py", "scripts/analyze_audit.py",
    "scripts/analyze_improvement.py", "scripts/generate_extra_tests.py", "scripts/plot_analysis.py",
    "data/raw/mbpp_sanitized_test.parquet", "data/manifests/dataset.json",
    "data/manifests/sample_seed_42.csv", "data/manifests/main_tasks.csv",
    "artifacts/mutants/main_manifest.csv", "artifacts/extra_tests/manifest.csv",
    "audit/annotations.csv", "audit/slice.jsonl", "audit/scorer.jsonl", "audit/baseline_predictions.csv",
    "artifacts/results/main_runs.csv", "artifacts/results/main_task_properties.csv",
    "artifacts/results/reference_runs.csv", "artifacts/results/main_run_metadata.json",
    "artifacts/results/main_run_summary.json", "artifacts/results/main_metrics.json",
    "artifacts/results/group_metrics.csv", "artifacts/results/audit_metrics.json",
    "artifacts/results/extended_runs.csv", "artifacts/results/improvement_metrics.json",
    "artifacts/results/alternative_solutions_results.csv",
    "artifacts/figures/false_passes_by_mutation_type.svg", "artifacts/figures/audit_scorer_vs_baseline.svg",
    "docs/dataset.md", "docs/results_schema.md", "docs/robustness.md",
]
# The report, the slides and the contribution notes must be in the repository.
DELIVERABLES = {
    "report": ["docs/report.pdf", "docs/report.md", "docs/report.docx"],
    "presentation": ["docs/presentation.pdf", "docs/presentation.pptx"],
    "contributions": ["docs/contributions.md"],
}


class CheckFailed(Exception):
    """A check found a problem; the message is stored as its detail."""


def normalized(value: Any) -> Any:
    """Round-trip through JSON so tuples and lists compare equal."""
    return json.loads(json.dumps(value, ensure_ascii=False))


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def check_required_files() -> str:
    missing = [path for path in REQUIRED_FILES if not (ROOT / path).is_file()]
    if missing:
        raise CheckFailed(f"missing: {', '.join(missing)}")
    return f"{len(REQUIRED_FILES)} files present"


def check_deliverables() -> str:
    found, missing = [], []
    for name, options in DELIVERABLES.items():
        present = [path for path in options if (ROOT / path).is_file()]
        (found if present else missing).append(present[0] if present else f"{name} ({' or '.join(options)})")
    if missing:
        raise CheckFailed(f"not in the repository: {'; '.join(missing)}")
    return ", ".join(found)


def check_manifest() -> str:
    rows = build_manifest.read_rows()
    build_manifest.validate_rows(rows)
    build_manifest.validate_main_assignments(rows)
    if build_manifest.TARGET.read_text(encoding="utf-8") != build_manifest.csv_text(rows):
        raise CheckFailed("artifacts/mutants/main_manifest.csv is not the current build of the source manifests")
    config = rx.load_config(ROOT / "configs" / "main.json")
    rx.validate_manifest(config, rx.load_manifest(config), rx.load_tasks())
    return f"{len(rows)} rows, {sum(row['group'] == 'main' for row in rows)} main mutants"


def check_saved_results(config_name: str) -> Callable[[], str]:
    def check() -> str:
        problems = rx.check_results(rx.load_config(ROOT / "configs" / config_name))
        if problems:
            raise CheckFailed("; ".join(problems))
        return "columns, statuses and the saved summary are consistent"

    return check


def check_main_metrics() -> str:
    report = analyze_results.analyze_main(
        RESULTS / "main_runs.csv", RESULTS / "main_task_properties.csv", RESULTS / "reference_runs.csv",
        RESULTS / "main_run_metadata.json", RESULTS / "alternative_solutions_results.csv",
    )
    if normalized(report) != load_json(RESULTS / "main_metrics.json"):
        raise CheckFailed("main_metrics.json differs from the metrics recomputed from the saved runs")
    with tempfile.TemporaryDirectory() as directory:
        rows = analyze_results.group_rows(report)
        analyze_results.write_csv(Path(directory) / "group_metrics.csv", list(rows[0]), rows)
        if (Path(directory) / "group_metrics.csv").read_text(encoding="utf-8") != (
            RESULTS / "group_metrics.csv"
        ).read_text(encoding="utf-8"):
            raise CheckFailed("group_metrics.csv differs from the recomputed table")
    rate = report["main_false_passes"]
    criterion = report["criterion"]
    return (
        f"false passes {rate['count']}/{rate['n']}, Wilson lower bound {criterion['wilson_lower_bound']:.4f}, "
        f"criterion applicable={criterion['applicable']} met={criterion['met']}"
    )


def check_audit_metrics() -> str:
    audit = ROOT / "audit"
    report, _ = analyze_audit.analyze(
        audit / "slice.jsonl", audit / "annotations.csv", audit / "scorer.jsonl", audit / "baseline_predictions.csv"
    )
    if normalized(report) != load_json(RESULTS / "audit_metrics.json"):
        raise CheckFailed("audit_metrics.json differs from the metrics recomputed from audit/")
    return f"{report['sample']['objects']} objects, {report['sample']['annotations']} annotations"


def check_improvement_metrics() -> str:
    saved = load_json(RESULTS / "improvement_metrics.json")
    recomputed = normalized(analyze_improvement.analyze_mutants(RESULTS / "extended_runs.csv"))
    different = [key for key, value in recomputed.items() if saved.get(key) != value]
    if different:
        raise CheckFailed(f"improvement_metrics.json differs from the saved extended run in: {', '.join(different)}")
    if normalized(analyze_improvement.coverage()) != saved["coverage"]:
        raise CheckFailed("improvement_metrics.json does not match artifacts/extra_tests/manifest.csv")
    main = recomputed["main_false_passes"]
    return f"false passes {main['before']['count']}/{main['before']['n']} -> {main['after']['count']}/{main['after']['n']}"


def check_rerun() -> str:
    """Repeat the main run in the sandbox and compare every verdict with the saved run."""
    if not rx.sandbox_available():
        raise CheckFailed("bwrap sandbox is not available; run inside the project's Docker image with --privileged")
    fields = [*rx.ROW_STATUS_FIELDS, "reference_stock_status", "stock_tests_passed", "status"]
    with tempfile.TemporaryDirectory() as directory:
        started = time.perf_counter()
        code = rx.main(["all", "--config", str(ROOT / "configs" / "main.json"), "--output-dir", directory])
        seconds = time.perf_counter() - started
        if code != 0:
            raise CheckFailed(f"run_experiment.py all exited with code {code}")
        saved = {row["mutation_id"]: row for row in rx.read_csv(RESULTS / "main_runs.csv")}
        fresh = {row["mutation_id"]: row for row in rx.read_csv(Path(directory) / "main_runs.csv")}
        different = sorted(
            mutation_id for mutation_id in saved.keys() | fresh.keys()
            if mutation_id not in saved or mutation_id not in fresh
            or any(saved[mutation_id][field] != fresh[mutation_id][field] for field in fields)
        )
        if different:
            raise CheckFailed(f"{len(different)} mutants changed their verdict: {', '.join(different[:10])}")
        saved_reference = {(row["task_id"], row["solution_kind"]): row["status"] for row in rx.read_csv(RESULTS / "reference_runs.csv")}
        fresh_reference = {(row["task_id"], row["solution_kind"]): row["status"] for row in rx.read_csv(Path(directory) / "reference_runs.csv")}
        if saved_reference != fresh_reference:
            raise CheckFailed("reference or stub statuses differ from the saved run")
    if seconds > CONTROL_RUN_LIMIT_SECONDS:
        raise CheckFailed(f"the control run took {seconds:.0f} s, the limit is {CONTROL_RUN_LIMIT_SECONDS} s")
    return f"{len(fresh)} mutants and {len(fresh_reference)} reference runs reproduced in {seconds:.0f} s"


CHECKS: list[tuple[str, str, Callable[[], str]]] = [
    ("required_files", "All required files are present", check_required_files),
    ("manifest_format", "The combined manifest is current and structurally valid", check_manifest),
    ("main_results_format", "Saved main run matches the documented format", check_saved_results("main.json")),
    ("extended_results_format", "Saved extended run matches the documented format", check_saved_results("extended.json")),
    ("main_metrics_reproduce", "Main metrics are reproduced from the saved runs", check_main_metrics),
    ("audit_metrics_reproduce", "Audit metrics are reproduced from audit/", check_audit_metrics),
    ("improvement_metrics_reproduce", "Improvement metrics are reproduced from the saved runs", check_improvement_metrics),
    ("report_and_slides_in_repository", "Report, slides and contribution notes are in the repository", check_deliverables),
]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--rerun", action="store_true", help="also repeat the main run in the sandbox")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args(argv)

    results = []
    for name, title, check in CHECKS:
        try:
            results.append({"check": name, "title": title, "status": "pass", "detail": check()})
        except CheckFailed as error:
            results.append({"check": name, "title": title, "status": "fail", "detail": str(error)})
        except Exception as error:  # a broken input is a failed check, not a crash of the checker
            results.append({"check": name, "title": title, "status": "fail", "detail": f"{type(error).__name__}: {error}"})
    rerun = {"check": "program_runs", "title": "The main run is repeated in the sandbox with the same verdicts"}
    if args.rerun:
        try:
            rerun.update(status="pass", detail=check_rerun())
        except CheckFailed as error:
            rerun.update(status="fail", detail=str(error))
    else:
        rerun.update(status="skipped", detail="pass --rerun inside the Docker image to execute it")
    results.append(rerun)

    counts = {status: sum(item["status"] == status for item in results) for status in ("pass", "fail", "skipped")}
    report = {"git_commit": rx.git_commit().get("commit"), **counts, "checks": results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for item in results:
        print(f"[{item['status']:>7}] {item['title']}: {item['detail']}")
    return 1 if counts["fail"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
