#!/usr/bin/env python3
"""Summarize saved MBPP pilot or main runs without executing candidate code."""

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

if __package__:
    from .analysis_io import RESULTS_ROOT, input_version, read_csv, write_csv, write_json
    from .analysis_stats import bootstrap_interval, proportion
else:
    from analysis_io import RESULTS_ROOT, input_version, read_csv, write_csv, write_json
    from analysis_stats import bootstrap_interval, proportion


MAIN_TYPES = ("boundary_shift", "operator_replacement", "edge_case_omission")
MUTATION_TYPES = {"main": MAIN_TYPES, "control": ("hardcode",)}
PILOT_STATUSES = {"pass", "assertion_failed", "runtime_error", "timeout", "sandbox_error"}
STOCK_STATUS_FIELDS = ("reference_stock_status", "mutant_stock_status")
VALIDATION_STATUS_FIELDS = ("reference_counterexample_status", "mutant_counterexample_status")
RUN_FIELDS = {
    "mutation_id", "sample_index", "task_id", "group", "mutation_type",
    "stock_tests_passed", "counterexample_proves_wrong", "mutant_counterexample_failure",
    *STOCK_STATUS_FIELDS, *VALIDATION_STATUS_FIELDS,
}
PROPERTY_FIELDS = {"sample_index", "task_id", "answer_category", "edge_test_count", "has_edge_test"}
BOOL_VALUES = {"true": True, "false": False}
SMALL_GROUP = 10
MIN_MAIN_MUTANTS = 150
THRESHOLD = 0.05


@dataclass(frozen=True)
class TaskProperties:
    sample_index: int
    answer_category: str
    has_edge_test: bool | None


@dataclass(frozen=True)
class MutationRun:
    task_id: int
    group: str
    mutation_type: str
    accepted: bool


def load_properties(path: Path) -> dict[int, TaskProperties]:
    properties = {}
    sample_indexes = set()
    for row in read_csv(path, PROPERTY_FIELDS):
        task_id = int(row["task_id"])
        index = int(row["sample_index"])
        edge_count = int(row["edge_test_count"]) if row["edge_test_count"] else None
        edge_flag = BOOL_VALUES.get(row["has_edge_test"])
        if task_id in properties or index in sample_indexes:
            raise ValueError(f"{path}: duplicate task ID or sample index for task {task_id}")
        unknown_edge = edge_count is None and not row["has_edge_test"]
        valid_edge = edge_count is not None and edge_count >= 0 and edge_flag is not None and edge_flag == (edge_count > 0)
        if not row["answer_category"] or not (unknown_edge or valid_edge):
            raise ValueError(f"{path}: invalid answer category or edge-test fields for task {task_id}")
        properties[task_id] = TaskProperties(index, row["answer_category"], edge_flag)
        sample_indexes.add(index)
    return properties


def load_pilot_runs(path: Path, properties: dict[int, TaskProperties]) -> tuple[list[MutationRun], dict, dict]:
    seen = set()
    runs = []
    references = {}
    exclusions = {}
    for row in read_csv(path, RUN_FIELDS):
        mutant_id = row["mutation_id"]
        task_id = int(row["task_id"])
        group, kind = row["group"], row["mutation_type"]
        if not mutant_id or mutant_id in seen:
            raise ValueError(f"{path}: empty or duplicate mutation ID {mutant_id!r}")
        seen.add(mutant_id)
        if task_id not in properties or properties[task_id].sample_index != int(row["sample_index"]):
            raise ValueError(f"{path}: missing or mismatched task properties for {mutant_id}")
        if kind not in MUTATION_TYPES.get(group, ()):
            raise ValueError(f"{path}: unexpected group and mutation type for {mutant_id}: {group!r}, {kind!r}")

        reference_stock, mutant_stock = (row[field] for field in STOCK_STATUS_FIELDS)
        reference_check, mutant_check = (row[field] for field in VALIDATION_STATUS_FIELDS)
        statuses = {reference_stock, mutant_stock, reference_check, mutant_check}
        if not statuses <= PILOT_STATUSES:
            raise ValueError(f"{path}: unknown status for {mutant_id}: {sorted(statuses - PILOT_STATUSES)}")
        accepted = mutant_stock == "pass"
        counterexample_valid = reference_check == "pass" and mutant_check != "pass"
        if (
            BOOL_VALUES.get(row["stock_tests_passed"]) != accepted
            or BOOL_VALUES.get(row["counterexample_proves_wrong"]) != counterexample_valid
            or row["mutant_counterexample_failure"] != mutant_check
        ):
            raise ValueError(f"{path}: contradictory flags for {mutant_id}")
        if references.setdefault(task_id, reference_stock) != reference_stock:
            raise ValueError(f"{path}: conflicting reference stock results for task {task_id}")

        reasons = [
            f"infrastructure failure in {field}"
            for field in ("mutant_stock_status", *VALIDATION_STATUS_FIELDS)
            if row[field] == "sandbox_error"
        ]
        if not counterexample_valid and "sandbox_error" not in (reference_check, mutant_check):
            reasons.append("counterexample does not prove the mutation wrong")
        if reasons:
            exclusions[mutant_id] = {"task_id": task_id, "group": group, "reasons": reasons}
        else:
            runs.append(MutationRun(task_id, group, kind, accepted))
        expected_status = "infra_error" if any(reason.startswith("infrastructure") for reason in reasons) else (
            "invalid_counterexample" if reasons else "ok"
        )
        if "status" in row and row["status"] != expected_status:
            raise ValueError(f"{path}: contradictory row status for {mutant_id}")

    return runs, references, dict(sorted(exclusions.items()))


def false_pass_rate(runs: list[MutationRun]) -> dict:
    return {
        **proportion(sum(run.accepted for run in runs), len(runs)),
        "tasks": len({run.task_id for run in runs}),
        "small_group": len(runs) < SMALL_GROUP,
    }


def cluster_bootstrap(runs: list[MutationRun]) -> dict:
    tasks = defaultdict(list)
    for run in runs:
        tasks[run.task_id].append(run.accepted)
    clusters = [(sum(values), len(values)) for _, values in sorted(tasks.items())]

    def rate(sample):
        return sum(count for count, _ in sample) / sum(n for _, n in sample)

    return {"unit": "task", "tasks": len(clusters), **bootstrap_interval(clusters, rate)}


def analyze_pilot(runs_path: Path, properties_path: Path) -> dict:
    properties = load_properties(properties_path)
    runs, references, exclusions = load_pilot_runs(runs_path, properties)
    main = [run for run in runs if run.group == "main"]
    hardcode = [run for run in runs if run.group == "control"]
    categories = sorted({item.answer_category for item in properties.values()})
    edge_groups = list(BOOL_VALUES.items())
    if any(item.has_edge_test is None for item in properties.values()):
        edge_groups.append(("unknown", None))
    groups = {
        "mutation_type": {kind: false_pass_rate([run for run in main if run.mutation_type == kind]) for kind in MAIN_TYPES},
        "answer_category": {
            category: false_pass_rate([run for run in main if properties[run.task_id].answer_category == category])
            for category in categories
        },
        "has_edge_test": {
            name: false_pass_rate([run for run in main if properties[run.task_id].has_edge_test == flag])
            for name, flag in edge_groups
        },
    }
    known_references = [status for status in references.values() if status != "sandbox_error"]
    overall = false_pass_rate(main)
    interval = overall["wilson_95"]
    return {
        "experiment": "pilot",
        "inputs": {"runs": input_version(runs_path), "task_properties": input_version(properties_path)},
        "sample": {
            "tasks_with_properties": len(properties),
            "mutation_rows": len(runs) + len(exclusions),
            "excluded_mutations": len(exclusions),
            "exclusion_reason_counts": dict(sorted(Counter(
                reason for row in exclusions.values() for reason in row["reasons"]
            ).items())),
        },
        "main_false_passes": {**overall, "task_bootstrap": cluster_bootstrap(main)},
        "hardcode_false_passes": false_pass_rate(hardcode),
        "reference_false_rejections": {
            **proportion(sum(status != "pass" for status in known_references), len(known_references)),
            "infrastructure_exclusions": sorted(task_id for task_id, status in references.items() if status == "sandbox_error"),
        },
        "stub_acceptances": {"value": None, "undefined_reason": "pilot runs do not include stubs"},
        "alternative_false_rejections": {"value": None, "undefined_reason": "pilot runs do not include validated alternatives"},
        "groups": groups,
        "small_group_below": SMALL_GROUP,
        "criterion": {
            "threshold": THRESHOLD,
            "minimum_main_mutants": MIN_MAIN_MUTANTS,
            "wilson_lower_bound": interval[0] if interval else None,
            "applicable": False,
            "met": None,
            "reason": "the final criterion is evaluated on the main experiment",
        },
        "excluded_mutations": exclusions,
    }


def group_rows(report: dict) -> list[dict]:
    rows = []
    for dimension, groups in report["groups"].items():
        for group, metrics in groups.items():
            lower, upper = metrics["wilson_95"] or (None, None)
            rows.append({
                "dimension": dimension, "group": group,
                "false_passes": metrics["count"], "mutants": metrics["n"], "tasks": metrics["tasks"],
                "rate": metrics["value"], "wilson_95_lower": lower, "wilson_95_upper": upper,
                "small_group": str(metrics["small_group"]).lower(),
            })
    return rows


def analyze_references(path: Path) -> dict:
    groups = {"reference": [], "stub": []}
    seen = set()
    for row in read_csv(path, {"task_id", "solution_kind", "status", "stock_tests_passed"}):
        task_id = int(row["task_id"])
        kind, status = row["solution_kind"], row["status"]
        if kind not in groups or status not in PILOT_STATUSES or (task_id, kind) in seen:
            raise ValueError(f"{path}: invalid or duplicate reference row for task {task_id}")
        if BOOL_VALUES.get(row["stock_tests_passed"]) != (status == "pass"):
            raise ValueError(f"{path}: contradictory reference flags for task {task_id}")
        seen.add((task_id, kind))
        groups[kind].append((task_id, status))
    results = {}
    for kind, entries in groups.items():
        defined = [status for _, status in entries if status != "sandbox_error"]
        count = sum(status != "pass" for status in defined) if kind == "reference" else defined.count("pass")
        results[kind] = {
            **proportion(count, len(defined)),
            "infrastructure_exclusions": sorted(task_id for task_id, status in entries if status == "sandbox_error"),
        }
    return results


def analyze_alternatives(path: Path) -> dict:
    """False rejections among independently validated alternative solutions."""
    fields = {"task_id", "independent_status", "reference_stock_status", "alternative_stock_status", "false_rejection"}
    rows = read_csv(path, fields)
    validated = []
    for row in rows:
        rejected = BOOL_VALUES.get(row["false_rejection"])
        if rejected is None:
            raise ValueError(f"{path}: invalid false_rejection flag for task {row['task_id']}")
        if row["independent_status"] != "pass" or row["reference_stock_status"] != "pass":
            continue
        if rejected != (row["alternative_stock_status"] != "pass"):
            raise ValueError(f"{path}: contradictory flags for task {row['task_id']}")
        validated.append(row)
    rejected_tasks = sorted(int(row["task_id"]) for row in validated if row["false_rejection"] == "true")
    return {
        **proportion(len(rejected_tasks), len(validated)),
        "alternatives": len(rows),
        "rejected_task_ids": rejected_tasks,
        "small_group": len(validated) < SMALL_GROUP,
    }


def analyze_main(
    runs_path: Path, properties_path: Path, references_path: Path, metadata_path: Path,
    alternatives_path: Path | None = None,
) -> dict:
    report = analyze_pilot(runs_path, properties_path)
    references = analyze_references(references_path)
    # Parse metadata so malformed input fails before results are written.
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if not isinstance(metadata, dict) or not metadata:
        raise ValueError(f"{metadata_path}: expected non-empty run metadata")
    report["experiment"] = "main"
    report["inputs"].update({"reference_runs": input_version(references_path), "metadata": input_version(metadata_path)})
    report["run_metadata"] = metadata
    report["reference_false_rejections"] = references["reference"]
    report["stub_acceptances"] = references["stub"]
    if alternatives_path is None:
        report["alternative_false_rejections"] = {"value": None, "undefined_reason": "validated alternative results not supplied"}
    else:
        report["inputs"]["alternative_results"] = input_version(alternatives_path)
        report["alternative_false_rejections"] = analyze_alternatives(alternatives_path)
    total = report["main_false_passes"]["n"]
    lower = report["main_false_passes"]["wilson_95"]
    applicable = total >= MIN_MAIN_MUTANTS
    report["criterion"].update({
        "applicable": applicable,
        "met": lower[0] > THRESHOLD if applicable else None,
        "reason": None if applicable else "fewer than 150 valid main mutants with defined results",
    })
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment", choices=("pilot", "preliminary", "main"), default="pilot")
    parser.add_argument("--runs", type=Path, default=RESULTS_ROOT / "pilot_runs.csv")
    parser.add_argument("--task-properties", type=Path, default=RESULTS_ROOT / "pilot_task_properties.csv")
    parser.add_argument("--reference-runs", type=Path)
    parser.add_argument("--metadata", type=Path)
    parser.add_argument("--alternative-results", type=Path, help="results of run_alternative_solutions.py")
    parser.add_argument("--output-dir", type=Path, default=RESULTS_ROOT)
    args = parser.parse_args(argv)
    try:
        if args.experiment in {"main", "preliminary"}:
            if not args.reference_runs or not args.metadata or args.runs.name == "pilot_runs.csv":
                raise ValueError("main analysis requires explicit runs, reference runs and metadata")
            report = analyze_main(
                args.runs, args.task_properties, args.reference_runs, args.metadata, args.alternative_results
            )
            if args.experiment == "preliminary":
                report["experiment"] = "preliminary"
                report["criterion"].update({
                    "applicable": False,
                    "met": None,
                    "reason": "the final experiment requires all assigned datasets",
                })
        else:
            report = analyze_pilot(args.runs, args.task_properties)
        rows = group_rows(report)
        write_json(args.output_dir / f"{args.experiment}_metrics.json", report)
        group_name = f"{args.experiment}_group_metrics.csv" if args.experiment != "main" else "group_metrics.csv"
        write_csv(args.output_dir / group_name, list(rows[0]), rows)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
