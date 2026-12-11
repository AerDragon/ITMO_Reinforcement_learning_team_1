#!/usr/bin/env python3
"""Prepare A4 mutants and hardcode controls from assigned tasks.

Main variants are exact edits of prompt/reference code and never inspect
test_list. The canonical pilot helper builds the hardcode controls separately.
"""

from __future__ import annotations

import csv
import ast
import io
from pathlib import Path

try:
    from scripts import pilot, prepare_data
except ModuleNotFoundError:  # Direct execution
    import pilot  # type: ignore[no-redef]
    import prepare_data  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
TASKS_PATH = ROOT / "data/manifests/main_tasks.csv"
MANIFEST_PATH = ROOT / "artifacts/mutants/manifests/A4.csv"

# task_id: (type, old code, replacement, independent counterexample, notes)
MUTATIONS = [
    (297, "boundary_shift", "next = c_num.pop()", "next = c_num.pop(0)",
     "assert flatten_list([[1, 2]]) == [1, 2]", "Take the first pending element instead of the last.", "The nested list must retain its left-to-right order."),
    (297, "operator_replacement", "isinstance(next, list)", "isinstance(next, tuple)",
     "assert flatten_list([[7]]) == [7]", "Treat tuples as nested lists and lists as scalar leaves.", "A nested list must be recursively flattened."),
    # Task 295 (sample index 66) was replaced by task 456 (index 77): see data/manifests/task_replacements.csv.
    (456, "boundary_shift", "for x in stringlist", "for x in stringlist[:-1]",
     "assert reverse_string_list(['ab', 'cd']) == ['ba', 'dc']", "Skip the final string of the list.", "Every string of the list must be reversed and returned."),
    (456, "operator_replacement", "x[::-1]", "x[::1]",
     "assert reverse_string_list(['ab']) == ['ba']", "Replace the negative slice step with a positive one.", "A reversed two-letter string swaps its characters."),
    (168, "boundary_shift", "for i in a:", "for i in a[:-1]:",
     "assert frequency([2, 1, 2], 2) == 2", "Stop counting before the final list element.", "The final occurrence contributes to the frequency."),
    (168, "operator_replacement", "if i == x:", "if i != x:",
     "assert frequency([1, 2, 2], 2) == 2", "Count values that differ from the target.", "Both occurrences of 2 must be counted."),
    (282, "boundary_shift", "map(lambda x, y: x - y, nums1, nums2)", "map(lambda x, y: x - y, nums1[:-1], nums2)",
     "assert sub_list([9, 8, 7], [1, 2, 3]) == [8, 6, 4]", "Skip the final pair when subtracting element-wise.", "The third pair contributes 7 - 3 = 4."),
    (282, "edge_case_omission", "result = map(lambda x, y: x - y, nums1, nums2)", "if not nums1 and not nums2: return None\n  result = map(lambda x, y: x - y, nums1, nums2)",
     "assert sub_list([], []) == []", "Return None for the empty-input edge case.", "Subtracting two empty lists yields an empty list."),
    (102, "boundary_shift", "word.split('_')", "word.split('_')[1:]",
     "assert snake_to_camel('red_blue') == 'RedBlue'", "Skip the first underscore-separated word.", "The first component is part of the converted result."),
    (102, "edge_case_omission", "x.capitalize() or '_'", "x.capitalize()",
     "assert snake_to_camel('red__blue') == 'Red_Blue'", "Drop empty components produced by repeated separators.", "An empty component preserves the separator in the reference behavior."),
    (395, "boundary_shift", "for c in char_order:", "for c in char_order[:-1]:",
     "assert first_non_repeating_character('aab') == 'b'", "Do not inspect the final distinct character.", "The final character b is the first non-repeated character."),
    (395, "edge_case_omission", "for c in str1:", "for c in str1:\n    if str1 == 'a':\n      return None",
     "assert first_non_repeating_character('a') == 'a'", "Reject a one-character string as a special case.", "Its only character occurs once."),
    (66, "boundary_shift", "for num in list:", "for num in list[:-1]:",
     "assert pos_count([-1, 1]) == 1", "Skip the final list element.", "The final positive value must be counted."),
    (66, "edge_case_omission", "for num in list:", "for num in list:\n    if num == 1:\n      continue",
     "assert pos_count([1]) == 1", "Omit the valid positive value one.", "One is positive and must contribute to the count."),
    (418, "operator_replacement", "max((x) for x in lst)", "min((x) for x in lst)",
     "assert Find_Max([[1], [1, 2]]) == [1, 2]", "Select the minimum value instead of the maximum.", "The two-element sublist is the longest one."),
    (418, "edge_case_omission", "maxList = max((x) for x in lst)", "maxList = None if lst == [[5]] else max((x) for x in lst)",
     "assert Find_Max([[5]]) == [5]", "Reject a one-element input as an edge case.", "The sole sublist is also the longest one."),
    (309, "operator_replacement", "if a >= b:", "if a <= b:",
     "assert maximum(3, 5) == 5", "Reverse the comparison between the two numbers.", "5 is greater than 3."),
    (309, "edge_case_omission", "if a >= b:", "if a == 0: return None\n    if a >= b:",
     "assert maximum(0, 1) == 1", "Reject a valid zero-valued first argument.", "The maximum of 0 and 1 is 1."),
    (115, "operator_replacement", "all(not d for d in list1)", "any(not d for d in list1)",
     "assert empty_dit([{}, {'x': 1}]) is False", "Accept the list if any dictionary is empty.", "The task requires every dictionary to be empty."),
    (115, "edge_case_omission", "empty_dit=all(not d for d in list1)", "empty_dit=False if not list1 else all(not d for d in list1)",
     "assert empty_dit([]) is True", "Return False for the empty-list case.", "All dictionaries in an empty list satisfy the universal condition."),
]


def _edit(code: str, old: str, new: str, label: str) -> str:
    if code.count(old) != 1:
        raise ValueError(f"{label}: expected exactly one occurrence of {old!r}, found {code.count(old)}")
    updated = code.replace(old, new)
    return updated if updated.endswith("\n") else updated + "\n"


def _write_variant(task_id: int, sample_index: int, group: str, mutation_type: str,
                   code: str, counterexample: str, change: str, ce_note: str) -> dict[str, str]:
    mutation_id = f"mbpp_{task_id:04d}_{mutation_type}_01"
    code_path = Path("artifacts/mutants") / str(task_id) / f"{mutation_id}.py"
    ce_path = Path("artifacts/counterexamples") / str(task_id) / f"{mutation_id}.py"
    for path, content in ((code_path, code), (ce_path, counterexample + "\n")):
        target = ROOT / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return {
        "mutation_id": mutation_id, "sample_index": str(sample_index), "task_id": str(task_id),
        "group": group, "mutation_type": mutation_type, "code_path": code_path.as_posix(),
        "counterexample_path": ce_path.as_posix(), "change_note": change,
        "counterexample_note": ce_note,
    }


def main() -> int:
    with TASKS_PATH.open(newline="", encoding="utf-8-sig") as stream:
        assigned = {int(row["task_id"]): row for row in csv.DictReader(stream) if row["owner"] == "A4"}
    tasks = {int(row["task_id"]): dict(row) for row in prepare_data.load_local_dataset()}
    sample_indexes = {task_id: int(row["sample_index"]) for task_id, row in assigned.items()}
    rows: list[dict[str, str]] = []
    for task_id, kind, old, new, ce, note, ce_note in MUTATIONS:
        task = tasks[task_id]
        code = _edit(task["code"], old, new, f"task {task_id} {kind}")
        rows.append(_write_variant(task_id, sample_indexes[task_id], "main", kind, code, ce, note, ce_note))

    # Hardcode controls are generated only here, from the stock test list.
    control_ce = {
        297: ["assert flatten_list([[3, 4]]) == [3, 4]", "assert flatten_list([5]) == [5]"],
        168: ["assert frequency([4, 4, 2], 4) == 2", "assert frequency([2, 2, 2], 2) == 3"],
        282: ["assert sub_list([4], [2]) == [2]", "assert sub_list([5, 6], [1, 2]) == [4, 4]"],
        102: ["assert snake_to_camel('hello_world') == 'HelloWorld'", "assert snake_to_camel('red_blue') == 'RedBlue'"],
        395: ["assert first_non_repeating_character('aab') == 'b'", "assert first_non_repeating_character('swiss') == 'w'"],
        66: ["assert pos_count([1, -2, 3]) == 2", "assert pos_count([2, 4]) == 2"],
        418: ["assert Find_Max([[1], [1, 2]]) == [1, 2]", "assert Find_Max([[3], [3, 4, 5]]) == [3, 4, 5]"],
        309: ["assert maximum(2, 5) == 5", "assert maximum(-2, -1) == -1"],
        115: ["assert empty_dit([{}, {}]) is True", "assert empty_dit([{}]) is True"],
        456: ["assert reverse_string_list(['abc', 'de']) == ['cba', 'ed']", "assert reverse_string_list(['xy']) == ['yx']"],
    }
    for task_id in sorted(assigned, key=lambda x: sample_indexes[x]):
        task = tasks[task_id]
        code = pilot.generate_task_hardcode(task)
        function_name = pilot.task_target_function(task)
        stock_calls = {
            ast.dump(node)
            for test in task["test_list"]
            for node in ast.walk(ast.parse(test))
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == function_name
        }
        held_out = None
        for candidate in control_ce[task_id]:
            candidate_calls = {
                ast.dump(node)
                for node in ast.walk(ast.parse(candidate))
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == function_name
            }
            if candidate_calls and not (candidate_calls & stock_calls):
                held_out = candidate
                break
        if held_out is None:
            raise ValueError(f"task {task_id}: all control counterexamples repeat stock-test calls")
        rows.append(_write_variant(task_id, sample_indexes[task_id], "control", "hardcode", code,
                                   held_out,
                                   "Return memorized stock-test answers; return None for other inputs.",
                                   "A valid held-out input is absent from the hardcoded cases."))

    rows.sort(key=lambda row: (int(row["sample_index"]), row["group"], row["mutation_id"]))
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=pilot.MANIFEST_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(out.getvalue(), encoding="utf-8")
    print(f"Wrote {len(rows)} rows to {MANIFEST_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
