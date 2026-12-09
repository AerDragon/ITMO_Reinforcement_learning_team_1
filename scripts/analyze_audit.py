#!/usr/bin/env python3
"""Compare saved scorer and baseline verdicts with the human audit."""

import argparse
import json
from collections import Counter, defaultdict
from math import comb
from pathlib import Path

if __package__:
    from .analysis_io import PROJECT_ROOT, RESULTS_ROOT, input_version, read_csv, write_csv, write_json
    from .analysis_stats import bootstrap_interval, proportion
else:
    from analysis_io import PROJECT_ROOT, RESULTS_ROOT, input_version, read_csv, write_csv, write_json
    from analysis_stats import bootstrap_interval, proportion


LABELS = ("correct", "incorrect", "unsure")
BINARY_LABELS = LABELS[:2]
RATERS = 4
PAIRS_PER_OBJECT = comb(RATERS, 2)


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig") as stream:
        rows = []
        for line_number, line in enumerate(stream, start=1):
            if line.strip():
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError(f"{path}:{line_number}: expected an object")
                rows.append(row)
        return rows


def index_by_id(rows: list[dict], field: str, values: tuple[str, ...], source: Path) -> dict[str, str]:
    indexed = {}
    for row in rows:
        object_id = row.get("id")
        value = row.get(field)
        if not isinstance(object_id, str) or not object_id or object_id in indexed:
            raise ValueError(f"{source}: invalid or duplicate ID {object_id!r}")
        if value not in values:
            raise ValueError(f"{source}: invalid {field} {value!r} for {object_id}")
        indexed[object_id] = value
    return indexed


def count_pairs(votes: list[tuple[int, ...]]) -> int:
    return sum(comb(count, 2) for counts in votes for count in counts)


def agreement(votes: list[tuple[int, ...]]) -> dict:
    pairs = len(votes) * PAIRS_PER_OBJECT
    matches = count_pairs(votes)

    def pairwise(sample):
        return count_pairs(sample) / (len(sample) * PAIRS_PER_OBJECT)

    def alpha(sample):
        # All core objects have four ratings, so each contributes equally.
        totals = tuple(map(sum, zip(*sample)))
        ratings = len(sample) * RATERS
        disagreeing_pairs = comb(ratings, 2) - sum(comb(count, 2) for count in totals)
        if not disagreeing_pairs:
            return None
        expected = disagreeing_pairs / comb(ratings, 2)
        return 1 - (1 - pairwise(sample)) / expected

    alpha_value = alpha(votes) if votes else None
    return {
        "objects": len(votes),
        "pairwise_agreement": {
            "matching_pairs": matches,
            "pairs": pairs,
            "value": matches / pairs if pairs else None,
            "undefined_reason": None if pairs else "no rating pairs",
            "object_bootstrap": bootstrap_interval(votes, pairwise),
        },
        "krippendorff_alpha_nominal": {
            "value": alpha_value,
            "undefined_reason": None if alpha_value is not None else "no expected disagreement",
            "object_bootstrap": bootstrap_interval(votes, alpha),
        },
    }


def comparison(humans: dict[str, str], verdicts: dict[str, str]) -> dict:
    confusion = Counter((human, verdicts[object_id]) for object_id, human in humans.items())
    tp = confusion["incorrect", "incorrect"]
    fp = confusion["correct", "incorrect"]
    fn = confusion["incorrect", "correct"]
    tn = confusion["correct", "correct"]
    f1_denominator = 2 * tp + fp + fn
    return {
        "confusion_matrix": {"true_positive": tp, "false_positive": fp, "false_negative": fn, "true_negative": tn},
        "accuracy": proportion(tp + tn, len(humans)),
        "precision": proportion(tp, tp + fp),
        "recall": proportion(tp, tp + fn),
        "f1": {
            "value": 2 * tp / f1_denominator if f1_denominator else None,
            "undefined_reason": None if f1_denominator else "no positive labels or predictions",
        },
    }


def analyze(slice_path: Path, annotations_path: Path, scorer_path: Path, baseline_path: Path) -> tuple[dict, list[dict]]:
    groups = index_by_id(read_jsonl(slice_path), "group", ("core", "second"), slice_path)
    scorer = index_by_id(read_jsonl(scorer_path), "verdict", BINARY_LABELS, scorer_path)
    baseline = index_by_id(read_csv(baseline_path, {"id", "verdict"}), "verdict", BINARY_LABELS, baseline_path)
    annotations = read_csv(annotations_path, {"id", "annotator", "label"})

    ratings = defaultdict(dict)
    for row in annotations:
        object_id, rater, label = row["id"], row["annotator"], row["label"]
        if not object_id or not rater or label not in LABELS or rater in ratings[object_id]:
            raise ValueError(f"{annotations_path}: invalid or duplicate annotation for {object_id!r}, {rater!r}")
        ratings[object_id][rater] = label

    for path, indexed in ((annotations_path, ratings), (scorer_path, scorer), (baseline_path, baseline)):
        missing = sorted(groups.keys() - indexed.keys())
        extra = sorted(indexed.keys() - groups.keys())
        if missing or extra:
            raise ValueError(f"{path}: ID mismatch with slice: missing={missing}, extra={extra}")

    raters = sorted({row["annotator"] for row in annotations})
    if len(raters) != RATERS:
        raise ValueError(f"Expected {RATERS} audit annotators, found {len(raters)}")

    core_votes = []
    humans = {"core": {}, "second": {}}
    excluded = {"core": [], "second": []}
    labels = []
    for object_id, group in sorted(groups.items()):
        votes = ratings[object_id]
        expected = RATERS if group == "core" else 1
        if len(votes) != expected:
            raise ValueError(f"{object_id}: expected {expected} ratings for {group}, found {len(votes)}")

        counts = Counter(votes.values())
        if group == "core":
            core_votes.append(tuple(counts[label] for label in LABELS))
        label = next((label for label in BINARY_LABELS if 2 * counts[label] > expected), None)
        reason = None
        if label is None:
            reason = "no strict binary majority" if group == "core" else "single rating is unsure"
            excluded[group].append(object_id)
        else:
            humans[group][object_id] = label
        labels.append({
            "id": object_id, "group": group, "ratings": expected,
            **{name: counts[name] for name in LABELS},
            "human_label": label, "exclusion_reason": reason,
            "scorer_verdict": scorer[object_id], "baseline_verdict": baseline[object_id],
        })

    report = {
        "inputs": {
            key: input_version(path) for key, path in {
                "slice": slice_path, "annotations": annotations_path, "scorer": scorer_path, "baseline": baseline_path,
            }.items()
        },
        "rules": {
            "positive_class": "incorrect",
            "core_human_label": "At least three of four votes for the same binary label.",
            "unsure": "Retained as a nominal category for agreement and in the voting denominator.",
            "second": "One rater per object. Binary labels are analyzed as lower-confidence single judgments.",
            "baseline": "Runs expressions from the examples without checking their returned values. The saved verdicts were reproduced by scripts/reproduce_baseline.py.",
        },
        "slice_design": {
            "source": "52 MBPP sanitized/test tasks at sample positions 20–71, selected to expose known failure modes",
            "design_key": "audit/design_key.jsonl",
            "intentionally_incorrect": 19,
            "reference_defects": 7,
            "incorrect_passing_tests_by_design": 20,
            "limitation": "The slice is intentionally enriched with difficult cases and does not estimate reliability in ordinary conditions. Annotators may have seen stock tests of overlapping tasks.",
        },
        "sample": {
            "objects": len(groups), "annotations": len(annotations), "annotators": raters,
            "annotation_labels": dict(sorted(Counter(row["label"] for row in annotations).items())),
        },
        "human_agreement": agreement(core_votes),
        "comparisons": {
            group: {
                "objects": len(humans[group]) + len(excluded[group]),
                "included": len(humans[group]),
                "excluded": len(excluded[group]),
                "excluded_ids": excluded[group],
                "scorer": comparison(humans[group], scorer),
                "baseline": comparison(humans[group], baseline),
            }
            for group in humans
        },
    }
    return report, labels


def main(argv: list[str] | None = None) -> int:
    audit = PROJECT_ROOT / "audit"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slice", type=Path, default=audit / "slice.jsonl")
    parser.add_argument("--annotations", type=Path, default=audit / "annotations.csv")
    parser.add_argument("--scorer", type=Path, default=audit / "scorer.jsonl")
    parser.add_argument("--baseline", type=Path, default=audit / "baseline_predictions.csv")
    parser.add_argument("--output-dir", type=Path, default=RESULTS_ROOT)
    args = parser.parse_args(argv)
    try:
        report, labels = analyze(args.slice, args.annotations, args.scorer, args.baseline)
        write_json(args.output_dir / "audit_metrics.json", report)
        write_csv(args.output_dir / "audit_human_labels.csv", list(labels[0]), labels)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
