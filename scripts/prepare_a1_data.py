#!/usr/bin/env python3
"""Write the A1 mutants, hardcode controls, counterexamples and manifest.

Main mutants are exact textual edits of the MBPP reference solution. They were
designed from the task prompt and the reference code only: this script reads
`test_list` in a single place, `write_controls`, where the hardcode control is
generated from the stock tests and a held-out counterexample is selected.
"""

from __future__ import annotations

import ast
import csv
import io
from dataclasses import dataclass
from pathlib import Path

try:
    from scripts import pilot, prepare_data
except ModuleNotFoundError:  # Direct execution: python scripts/prepare_a1_data.py
    import pilot  # type: ignore[no-redef]
    import prepare_data  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "artifacts" / "mutants" / "manifests" / "A1.csv"


@dataclass(frozen=True)
class Mutation:
    task_id: int
    mutation_type: str
    edits: tuple[tuple[str, str], ...]
    counterexample: str
    change_note: str
    counterexample_note: str


@dataclass(frozen=True)
class Control:
    task_id: int
    # Candidate held-out asserts; the first one whose call is absent from the stock tests is used.
    candidates: tuple[str, ...]


MUTATIONS = [
    Mutation(
        116, "boundary_shift",
        (("''.join(map(str,nums))", "''.join(map(str,nums[:-1]))"),),
        "assert tuple_to_int((4, 5, 6)) == 456",
        "Join all elements except the last one.",
        "The last element must contribute the final digit.",
    ),
    Mutation(
        116, "operator_replacement",
        (("int(''.join(map(str,nums)))", "sum(map(int,nums))"),),
        "assert tuple_to_int((1, 2)) == 12",
        "Replace digit concatenation with addition.",
        "Concatenating 1 and 2 gives 12, not their sum.",
    ),
    Mutation(
        262, "boundary_shift",
        (("list1[:L], list1[L:]", "list1[:L + 1], list1[L + 1:]"),),
        "assert split_two_parts([1, 2, 3, 4], 2) == ([1, 2], [3, 4])",
        "Split one position too late.",
        "The first part must have exactly L elements.",
    ),
    Mutation(
        262, "operator_replacement",
        (("list1[:L], list1[L:]", "list1[:L], list1[-L:]"),),
        "assert split_two_parts([1, 2, 3, 4, 5], 2) == ([1, 2], [3, 4, 5])",
        "Negate the start index of the second slice.",
        "The second part must hold every element after the first L, not the last L.",
    ),
    Mutation(
        291, "boundary_shift",
        (("range(3,n+1)", "range(3,n)"),),
        "assert count_no_of_ways(3, 2) == 6",
        "Stop the recurrence one post early.",
        "The value for the last post must be computed.",
    ),
    Mutation(
        291, "operator_replacement",
        (("(k - 1) * (dp[i - 1] + dp[i - 2])", "(k + 1) * (dp[i - 1] + dp[i - 2])"),),
        "assert count_no_of_ways(4, 2) == 10",
        "Replace k - 1 with k + 1 in the recurrence.",
        "A post that differs from the previous one has k - 1 colour choices.",
    ),
    Mutation(
        19, "boundary_shift",
        (
            ("set(arraynums)", "set(arraynums[1:])"),
            ("len(arraynums) != len(nums_set)", "len(arraynums[1:]) != len(nums_set)"),
        ),
        "assert test_duplicate([1, 2, 1]) == True",
        "Skip the first element when collecting and counting values.",
        "A duplicate of the first element must be detected.",
    ),
    Mutation(
        19, "operator_replacement",
        (("len(arraynums) != len(nums_set)", "len(arraynums) == len(nums_set)"),),
        "assert test_duplicate([4, 4]) == True",
        "Replace != with == in the length comparison.",
        "A repeated value must be reported as a duplicate.",
    ),
    Mutation(
        278, "boundary_shift",
        (("enumerate(test_tup)", "enumerate(test_tup, 1)"),),
        "assert count_first_elements((1, 2, (3,), 4)) == 2",
        "Start counting positions from one.",
        "Two elements precede the nested tuple.",
    ),
    Mutation(
        278, "edge_case_omission",
        (("enumerate(test_tup)", "enumerate(test_tup[1:], 1)"),),
        "assert count_first_elements(((1, 2), 3, 4)) == 0",
        "Never inspect the first element for being the nested tuple.",
        "A nested tuple in the first position has zero elements before it.",
    ),
    Mutation(
        103, "boundary_shift",
        (("m >= n or n == 0", "m >= n - 1 or n == 0"),),
        "assert eulerian_num(3, 2) == 1",
        "Shift the zero guard from m >= n to m >= n - 1.",
        "a(n, n - 1) equals one, not zero.",
    ),
    Mutation(
        103, "edge_case_omission",
        (("\tif (m == 0): \n\t\treturn 1 \n", ""),),
        "assert eulerian_num(1, 0) == 1",
        "Remove the base case m == 0.",
        "a(n, 0) equals one for every positive n.",
    ),
    Mutation(
        398, "boundary_shift",
        (("for n in nums", "for n in nums[:-1]"),),
        "assert sum_of_digits([10, 2, 56]) == 14",
        "Skip the last number of the list.",
        "Digits of the last number must be added.",
    ),
    Mutation(
        398, "edge_case_omission",
        ((" if el.isdigit()", ""),),
        "assert sum_of_digits([-12, 5]) == 8",
        "Drop the filter that skips non-digit characters.",
        "The minus sign of a negative number is not a digit.",
    ),
    Mutation(
        306, "operator_replacement",
        (("if dp[i - 1][i] + a[j] > dp[i - 1][j]:", "if dp[i - 1][i] + a[j] < dp[i - 1][j]:"),),
        "assert max_sum_increasing_subseq([3, 4, 5, 10], 4, 2, 3) == 22",
        "Replace > with < when choosing between two candidate sums.",
        "The larger sum 3 + 4 + 5 + 10 must be kept.",
    ),
    Mutation(
        306, "edge_case_omission",
        (("\t\telse:\n\t\t\tdp[0][i] = a[i]\n", "\t\telse:\n\t\t\tdp[0][i] = a[i] + a[0]\n"),),
        "assert max_sum_increasing_subseq([5, 1, 6, 2, 7], 5, 0, 3) == 2",
        "Add the first element even when the current one does not exceed it.",
        "An element smaller than the first one cannot extend it.",
    ),
    Mutation(
        394, "operator_replacement",
        (("if ele in temp:", "if ele not in temp:"),),
        "assert check_distinct((1, 2, 3)) == True",
        "Replace in with not in in the membership test.",
        "A tuple of different values has no duplicates.",
    ),
    Mutation(
        394, "edge_case_omission",
        (("temp = set()", "temp = {test_tup[0]}"), ("for ele in test_tup:", "for ele in test_tup[1:]:")),
        "assert check_distinct(()) == True",
        "Seed the seen set with the first element without checking that it exists.",
        "An empty tuple has no duplicates.",
    ),
    Mutation(
        464, "operator_replacement",
        (("all(x == n", "any(x == n"),),
        "assert check_value({'a': 1, 'b': 2}, 1) == False",
        "Replace all with any.",
        "One matching value is not enough when another value differs.",
    ),
    Mutation(
        464, "edge_case_omission",
        (("all(x == n for x in dict.values())", "list(dict.values())[0] == n and all(x == n for x in dict.values())"),),
        "assert check_value({}, 5) == True",
        "Read the first value without checking that the dictionary is non-empty.",
        "An empty dictionary has no value that differs.",
    ),
]

CONTROLS = [
    Control(116, ("assert tuple_to_int((7, 8, 9)) == 789", "assert tuple_to_int((9, 1)) == 91")),
    Control(262, ("assert split_two_parts([9, 8, 7], 1) == ([9], [8, 7])", "assert split_two_parts([1, 2, 3, 4, 5, 6], 4) == ([1, 2, 3, 4], [5, 6])")),
    Control(291, ("assert count_no_of_ways(5, 3) == 180", "assert count_no_of_ways(6, 2) == 26")),
    Control(19, ("assert test_duplicate([7, 8, 7]) == True", "assert test_duplicate([10, 20, 30, 40]) == False")),
    Control(278, ("assert count_first_elements((9, 8, 7, (1,), 2)) == 3", "assert count_first_elements((5, (6, 7), 8)) == 1")),
    Control(103, ("assert eulerian_num(5, 2) == 66", "assert eulerian_num(6, 1) == 57")),
    Control(398, ("assert sum_of_digits([123, 45]) == 15", "assert sum_of_digits([7, 70, 700]) == 21")),
    Control(306, ("assert max_sum_increasing_subseq([10, 20, 5, 30], 4, 1, 3) == 60", "assert max_sum_increasing_subseq([1, 2, 3, 4], 4, 1, 3) == 7")),
    Control(394, ("assert check_distinct((7, 8, 9, 7)) == False", "assert check_distinct((11, 22, 33)) == True")),
    Control(464, ("assert check_value({'x': 3, 'y': 3}, 3) == True", "assert check_value({'x': 3, 'y': 4}, 3) == False")),
]


def apply_edits(code: str, edits: tuple[tuple[str, str], ...], label: str) -> str:
    for old, new in edits:
        if code.count(old) != 1:
            raise ValueError(f"{label}: expected exactly one occurrence of {old!r}")
        code = code.replace(old, new)
    return code if code.endswith("\n") else code + "\n"


def _calls(source: str, function_name: str) -> set[str]:
    return {
        ast.dump(node)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == function_name
    }


def held_out_counterexample(task: dict, control: Control) -> str:
    function_name = pilot.task_target_function(task)
    stock_calls = set().union(*(_calls(test, function_name) for test in task["test_list"]))
    for candidate in control.candidates:
        if not _calls(candidate, function_name) & stock_calls:
            return candidate
    raise ValueError(f"task {control.task_id}: every candidate counterexample repeats a stock-test call")


def _write(path: Path, text: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return str(path.relative_to(ROOT))


def _row(sample_index: str, task_id: int, group: str, mutation_type: str, code: str, counterexample: str,
         change_note: str, counterexample_note: str) -> dict[str, str]:
    mutation_id = f"mbpp_{task_id:04d}_{mutation_type}_01"
    return {
        "mutation_id": mutation_id,
        "sample_index": sample_index,
        "task_id": str(task_id),
        "group": group,
        "mutation_type": mutation_type,
        "code_path": _write(ROOT / "artifacts" / "mutants" / str(task_id) / f"{mutation_id}.py", code),
        "counterexample_path": _write(
            ROOT / "artifacts" / "counterexamples" / str(task_id) / f"{mutation_id}.py", counterexample + "\n"
        ),
        "change_note": change_note,
        "counterexample_note": counterexample_note,
    }


def main() -> int:
    tasks = {int(row["task_id"]): dict(row) for row in prepare_data.load_local_dataset()}
    with prepare_data.SAMPLE_MANIFEST_PATH.open(newline="", encoding="utf-8") as stream:
        sample_index = {int(row["task_id"]): row["sample_index"] for row in csv.DictReader(stream)}

    rows = []
    for mutation in MUTATIONS:
        label = f"task {mutation.task_id} {mutation.mutation_type}"
        code = apply_edits(tasks[mutation.task_id]["code"], mutation.edits, label)
        rows.append(_row(
            sample_index[mutation.task_id], mutation.task_id, "main", mutation.mutation_type, code,
            mutation.counterexample, mutation.change_note, mutation.counterexample_note,
        ))
    for control in CONTROLS:
        task = tasks[control.task_id]
        rows.append(_row(
            sample_index[control.task_id], control.task_id, "control", "hardcode",
            pilot.generate_task_hardcode(task), held_out_counterexample(task, control),
            "Return memorized stock-test answers; return None for other inputs.",
            "A valid held-out input is absent from the hardcoded cases.",
        ))

    rows.sort(key=lambda row: (int(row["sample_index"]), row["group"], row["mutation_id"]))
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=pilot.MANIFEST_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(output.getvalue(), encoding="utf-8")
    print(f"Wrote {len(rows)} rows to {MANIFEST_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
