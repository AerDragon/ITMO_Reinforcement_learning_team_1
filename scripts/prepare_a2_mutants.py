#!/usr/bin/env python3
"""Prepare A2 main variants from prompt/reference only (never read stock tests)."""

from __future__ import annotations

import ast
import csv
import io
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq


ROOT = Path(__file__).resolve().parents[1]
TASKS_PATH = ROOT / "data/manifests/main_tasks.csv"
RAW_PATH = ROOT / "data/raw/mbpp_sanitized_test.parquet"
MANIFEST_PATH = ROOT / "artifacts/mutants/manifests/A2.csv"
FIELDS = [
    "mutation_id", "sample_index", "task_id", "group", "mutation_type",
    "code_path", "counterexample_path", "change_note", "counterexample_note",
]


# Each entry changes one small fragment of the reference. The paired assert is
# derived from the task statement/reference and intentionally does not reuse
# the stock test list or another participant's counterexample.
MUTATIONS: dict[int, list[dict[str, str]]] = {
    235: [
        {"type": "boundary_shift", "old": "count+=1", "new": "count+=2", "assert": "assert even_bit_set_number(8) == 10", "change": "Advance the bit-position counter by two, skipping alternating positions.", "counterexample": "Input 8 requires setting bit position one; the reference returns 10, while the shifted counter skips that bit and returns 8."},
        {"type": "operator_replacement", "old": "return (n | res)", "new": "return (n & res)", "assert": "assert even_bit_set_number(1) == 1", "change": "Replace the final bitwise OR with AND.", "counterexample": "Input 1 must be preserved; the reference returns 1, while AND with the initially empty mask returns 0."},
    ],
    111: [
        {"type": "boundary_shift", "old": "*map(set, nestedlist)", "new": "*map(set, nestedlist[:-1])", "assert": "assert common_in_nested_lists([[1, 2], [1, 3], [2, 3]]) == []", "change": "Exclude the last nested list from the intersection.", "counterexample": "The three lists have no common item; omitting the last list incorrectly leaves 1."},
        {"type": "operator_replacement", "old": "set.intersection", "new": "set.union", "assert": "assert common_in_nested_lists([[1, 2], [1, 3], [2, 3]]) == []", "change": "Replace set intersection with set union.", "counterexample": "The three lists have no common item; their union is non-empty."},
    ],
    245: [
        {"type": "boundary_shift", "old": "range(0, i)", "new": "range(0, i - 1)", "assert": "assert max_sum([1, 2]) == 3", "change": "Stop the increasing-subsequence predecessor loop one index early.", "counterexample": "The increasing pair [1, 2] has sum 3; the shifted loop drops its predecessor."},
        {"type": "operator_replacement", "old": "max_sum = max(max_sum, i + j - k)", "new": "max_sum = min(max_sum, i + j - k)", "assert": "assert max_sum([1, 2]) == 3", "change": "Replace the maximum accumulator with a minimum accumulator.", "counterexample": "The maximum bitonic-subsequence sum for [1, 2] is 3; a minimum accumulator returns negative infinity."},
    ],
    285: [
        {"type": "boundary_shift", "old": "patterns = 'ab{2,3}'", "new": "patterns = 'ab{3,3}'", "assert": "assert text_match_two_three('abb') is True", "change": "Raise the minimum accepted run of b characters from two to three.", "counterexample": "The substring 'abb' contains a followed by two b characters and must match."},
        {"type": "operator_replacement", "old": "re.search(patterns,  text)", "new": "re.match(patterns,  text)", "assert": "assert text_match_two_three('xabb') is True", "change": "Replace substring search with a prefix-only match.", "counterexample": "The requested pattern occurs after the leading x; search finds it, match does not."},
    ],
    130: [
        {"type": "boundary_shift", "old": "for i in nums:", "new": "for i in nums[:-1]:", "assert": "assert max_occurrences([1, 2, 2]) == 2", "change": "Stop counting before the final list element.", "counterexample": "The last 2 establishes the highest frequency; excluding it changes the winner."},
        {"type": "operator_replacement", "old": "result = max(dict.items(), key=lambda x: x[1])", "new": "result = min(dict.items(), key=lambda x: x[1])", "assert": "assert max_occurrences([1, 1, 2, 2, 2]) == 2", "change": "Select the least frequent item instead of the most frequent.", "counterexample": "Value 2 occurs three times and is the mode; the mutant selects value 1."},
    ],
    426: [
        {"type": "boundary_shift", "old": "filter(lambda x: x%2 != 0, nums)", "new": "filter(lambda x: x%2 != 0, nums[:-1])", "assert": "assert filter_oddnumbers([2, 3]) == [3]", "change": "Exclude the final number before filtering.", "counterexample": "The final odd value 3 must be retained."},
        {"type": "operator_replacement", "old": "x%2 != 0", "new": "x%2 == 0", "assert": "assert filter_oddnumbers([1, 2]) == [1]", "change": "Reverse the odd-number predicate.", "counterexample": "The reference retains 1 and excludes 2; the mutant does the reverse."},
    ],
    12: [
        {"type": "boundary_shift", "old": "sorted(M, key=sum)", "new": "sorted(M[:-1], key=sum)", "assert": "assert sort_matrix([[0], [1], [-1]]) == [[-1], [0], [1]]", "change": "Drop the last row before sorting.", "counterexample": "The last row has the smallest sum and must appear first."},
        {"type": "edge_case_omission", "old": "result = sorted(M, key=sum)\n    return result", "new": "if not M:\n        return None\n    result = sorted(M, key=sum)\n    return result", "assert": "assert sort_matrix([]) == []", "change": "Return None for an empty matrix instead of its sorted empty result.", "counterexample": "Sorting an empty collection returns []; the mutant rejects this valid edge input."},
    ],
    411: [
        {"type": "boundary_shift", "old": "word.split('_')", "new": "word.split('_')[1:]", "assert": "assert snake_to_camel('foo_bar') == 'FooBar'", "change": "Skip the first underscore-separated word.", "counterexample": "The first component 'foo' is part of the converted result."},
        {"type": "edge_case_omission", "old": "return ''.join(x.capitalize() or '_' for x in word.split('_'))", "new": "return None if word == 'a' else ''.join(x.capitalize() or '_' for x in word.split('_'))", "assert": "assert snake_to_camel('a') == 'A'", "change": "Return None for a valid one-character snake-case word.", "counterexample": "The one-character input 'a' converts to 'A' under the reference."},
    ],
    425: [
        {"type": "boundary_shift", "old": "range(len(list1))", "new": "range(len(list1) - 1)", "assert": "assert count_element_in_list([[1], [2], [1]], 1) == 2", "change": "Stop scanning before the last sublist.", "counterexample": "The last sublist contains the target and contributes to the count."},
        {"type": "edge_case_omission", "old": "    ctr = 0", "new": "    if not list1:\n        return None\n    ctr = 0", "assert": "assert count_element_in_list([], 1) == 0", "change": "Reject an empty list rather than returning a count of zero.", "counterexample": "No sublists contain the target when the input is empty, so the count is zero."},
    ],
    93: [
        {"type": "boundary_shift", "old": "elif b==1:", "new": "elif b==2:", "assert": "assert power(2, 2) == 4", "change": "Shift the exponent base-case boundary from one to two.", "counterexample": "The square of 2 is 4; the shifted base case returns 2."},
        {"type": "edge_case_omission", "old": "if b==0:\n\t\treturn 1", "new": "if b==0:\n\t\treturn 0", "assert": "assert power(2, 0) == 1", "change": "Return zero rather than one for a zero exponent.", "counterexample": "Any nonzero number to exponent zero equals one."},
    ],
    393: [
        {"type": "boundary_shift", "old": "for x in input_list", "new": "for x in input_list[:-1]", "assert": "assert max_length_list([[1], [1, 2, 3]]) == (3, [1, 2, 3])", "change": "Exclude the final sublist while calculating the maximum length.", "counterexample": "The last sublist is the longest; its length must be three."},
        {"type": "edge_case_omission", "old": "def max_length_list(input_list):", "new": "def max_length_list(input_list):\n    if len(input_list) == 1:\n        return (0, [])", "assert": "assert max_length_list([[5]]) == (1, [5])", "change": "Handle a one-element list as empty instead of returning its sole longest sublist.", "counterexample": "A single sublist of length one is also the longest sublist."},
    ],
    461: [
        {"type": "boundary_shift", "old": "range(len(str))", "new": "range(len(str) - 1)", "assert": "assert upper_ctr('A') == 1", "change": "Stop before scanning the final character.", "counterexample": "The only character is uppercase and must be counted."},
        {"type": "edge_case_omission", "old": "def upper_ctr(str):", "new": "def upper_ctr(str):\n    if len(str) == 1:\n        return 0", "assert": "assert upper_ctr('A') == 1", "change": "Return zero for every single-character input.", "counterexample": "The one-character string 'A' contains one uppercase character."},
    ],
    163: [
        {"type": "boundary_shift", "old": "tan(pi / s)", "new": "tan(pi / (s - 1))", "assert": "assert abs(area_polygon(4, 2) - 4.0) < 1e-9", "change": "Use one fewer side when calculating the polygon angle.", "counterexample": "A square with side length two has area four."},
        {"type": "edge_case_omission", "old": "def area_polygon(s, l):", "new": "def area_polygon(s, l):\n  if s == 3:\n    return 0", "assert": "assert abs(area_polygon(3, 2) - 3 ** 0.5) < 1e-9", "change": "Return zero for the minimum valid polygon, a triangle.", "counterexample": "An equilateral triangle of side two has area sqrt(3)."},
    ],
    441: [
        {"type": "operator_replacement", "old": "surfacearea= 6*l*l", "new": "surfacearea= 6+l+l", "assert": "assert surfacearea_cube(2) == 24", "change": "Replace multiplication in the cube area formula with addition.", "counterexample": "A cube of side two has six faces of area four, total 24."},
        {"type": "edge_case_omission", "old": "def surfacearea_cube(l):", "new": "def surfacearea_cube(l):\n  if l == 1:\n    return 0", "assert": "assert surfacearea_cube(1) == 6", "change": "Return zero for a unit-side cube.", "counterexample": "A cube with side one has surface area six."},
    ],
    92: [
        {"type": "operator_replacement", "old": "n[i - 2] != n[i]", "new": "n[i - 2] == n[i]", "assert": "assert is_undulating(121) is True", "change": "Reverse the alternating-digit equality check.", "counterexample": "Digits 1-2-1 alternate, so the number is undulating."},
        {"type": "edge_case_omission", "old": "if (len(n) <= 2):", "new": "if (len(n) < 2):", "assert": "assert is_undulating(12) is False", "change": "Let two-digit values fall through the undulating-number loop.", "counterexample": "The task definition/reference treats numbers of at most two digits as not undulating."},
    ],
    457: [
        {"type": "operator_replacement", "old": "return min(lst, key=len)", "new": "return max(lst, key=len)", "assert": "assert Find_Min([[1], [1, 2]]) == [1]", "change": "Select the longest sublist instead of the shortest.", "counterexample": "The one-element sublist has the minimum length."},
        {"type": "edge_case_omission", "old": "def Find_Min(lst):", "new": "def Find_Min(lst):\n    if len(lst) == 1:\n        return []", "assert": "assert Find_Min([[5]]) == [5]", "change": "Treat a single available sublist as though no minimum exists.", "counterexample": "The sole sublist is necessarily the shortest."},
    ],
    412: [
        {"type": "operator_replacement", "old": "i % 2 != 0", "new": "i % 2 == 0", "assert": "assert remove_odd([1, 2]) == [2]", "change": "Remove even numbers instead of odd numbers.", "counterexample": "The reference removes 1 and keeps 2; the mutant removes 2."},
        {"type": "edge_case_omission", "old": "def remove_odd(l):", "new": "def remove_odd(l):\n    if not l:\n        return [0]", "assert": "assert remove_odd([]) == []", "change": "Return a fabricated element for an empty input list.", "counterexample": "Removing odd numbers from an empty list leaves it empty."},
    ],
    162: [
        {"type": "operator_replacement", "old": "return n + sum_series(n - 2)", "new": "return n * sum_series(n - 2)", "assert": "assert sum_series(3) == 4", "change": "Replace addition of the next series term with multiplication.", "counterexample": "The series for 3 is 3 + 1 = 4; the mutant returns 3 * 1 = 3."},
        {"type": "edge_case_omission", "old": "def sum_series(n):", "new": "def sum_series(n):\n  if n == 0:\n    return 1", "assert": "assert sum_series(0) == 0", "change": "Return one for the zero-length series.", "counterexample": "For n=0 there are no positive terms to add."},
    ],
    471: [
        {"type": "operator_replacement", "old": "(mul * (arr[i] % n))", "new": "(mul + (arr[i] % n))", "assert": "assert find_remainder([2, 2], 5) == 4", "change": "Replace multiplication of the running product with addition.", "counterexample": "The product 2*2 modulo 5 is 4; repeated addition in this loop yields 0."},
        {"type": "edge_case_omission", "old": "def find_remainder(arr, n):", "new": "def find_remainder(arr, n):\n    if n == 1:\n        return 1", "assert": "assert find_remainder([2], 1) == 0", "change": "Return one for modulus one instead of reducing the product modulo one.", "counterexample": "Every integer modulo one is zero."},
    ],
    458: [
        {"type": "operator_replacement", "old": "area=l*b", "new": "area=l+b", "assert": "assert rectangle_area(3, 4) == 12", "change": "Replace multiplication of side lengths with addition.", "counterexample": "A 3-by-4 rectangle has area 12."},
        {"type": "edge_case_omission", "old": "def rectangle_area(l,b):", "new": "def rectangle_area(l,b):\n  if l == 1:\n    return 0", "assert": "assert rectangle_area(1, 3) == 3", "change": "Return zero when the first side has unit length.", "counterexample": "A 1-by-3 rectangle has area three."},
    ],
}


def load_task_rows() -> tuple[list[dict[str, str]], dict[int, dict[str, Any]]]:
    with TASKS_PATH.open(newline="", encoding="utf-8-sig") as stream:
        task_rows = list(csv.DictReader(stream))
    # Deliberately exclude test_list: mutation design is based on statement and reference.
    parquet_rows = pq.read_table(RAW_PATH, columns=["task_id", "prompt", "code", "test_imports"]).to_pylist()
    dataset = {int(row["task_id"]): row for row in parquet_rows}
    return task_rows, dataset


def function_name(source: str) -> str:
    tree = ast.parse(source)
    names = [node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if not names:
        raise ValueError("Reference has no top-level function")
    return names[0]


def apply_change(source: str, mutation: dict[str, str]) -> str:
    old, new = mutation["old"], mutation["new"]
    if source.count(old) != 1:
        raise ValueError(f"Expected exactly one occurrence of {old!r}, found {source.count(old)}")
    mutated = source.replace(old, new, 1)
    ast.parse(mutated)
    return mutated


def write_csv(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    path.write_text(out.getvalue(), encoding="utf-8", newline="")


def prepare() -> tuple[int, int]:
    task_rows, dataset = load_task_rows()
    a2_tasks = {int(row["task_id"]): row for row in task_rows if row["owner"] == "A2"}
    if set(a2_tasks) != set(MUTATIONS):
        raise ValueError(f"A2 task IDs do not match mutation catalog: {sorted(a2_tasks)}")

    enriched_fields = list(task_rows[0]) + ["prompt", "code", "function_name", "test_imports"]
    enriched_rows = []
    for row in task_rows:
        task = dataset[int(row["task_id"])]
        enriched_rows.append({
            **row,
            "prompt": task["prompt"],
            "code": task["code"],
            "function_name": function_name(task["code"]),
            "test_imports": "\n".join(task["test_imports"] or []),
        })

    with MANIFEST_PATH.open(newline="", encoding="utf-8") as stream:
        manifest_rows = list(csv.DictReader(stream))
    written_rows = []
    for task_id, mutations in MUTATIONS.items():
        task_row = a2_tasks[task_id]
        reference = dataset[task_id]["code"]
        expected_types = {task_row["assigned_main_type_1"], task_row["assigned_main_type_2"]}
        if {mutation["type"] for mutation in mutations} != expected_types:
            raise ValueError(f"Task {task_id}: catalog does not match assigned mutation types")
        for mutation in mutations:
            suffix = "01"
            mutation_id = f"mbpp_{task_id:04d}_{mutation['type']}_{suffix}"
            code_path = f"artifacts/mutants/{task_id}/mbpp_{task_id:04d}_{mutation['type']}_{suffix}.py"
            ce_path = f"artifacts/counterexamples/{task_id}/mbpp_{task_id:04d}_{mutation['type']}_{suffix}.py"
            (ROOT / code_path).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / ce_path).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / code_path).write_text(apply_change(reference, mutation), encoding="utf-8")
            (ROOT / ce_path).write_text(mutation["assert"] + "\n", encoding="utf-8")
            new_row = {
                "mutation_id": mutation_id,
                "sample_index": task_row["sample_index"],
                "task_id": str(task_id),
                "group": "main",
                "mutation_type": mutation["type"],
                "code_path": code_path,
                "counterexample_path": ce_path,
                "change_note": mutation["change"],
                "counterexample_note": mutation["counterexample"],
            }
            matches = [index for index, row in enumerate(manifest_rows) if row["mutation_id"] == mutation_id]
            if len(matches) > 1:
                raise ValueError(f"Duplicate mutation ID in A2 manifest: {mutation_id}")
            if matches:
                manifest_rows[matches[0]] = new_row
            else:
                manifest_rows.append(new_row)
            written_rows.append(new_row)
    manifest_rows.sort(key=lambda row: (int(row["sample_index"]), row["group"], row["mutation_id"]))
    write_csv(TASKS_PATH, enriched_fields, enriched_rows)
    write_csv(MANIFEST_PATH, FIELDS, manifest_rows)
    return len(written_rows), len(manifest_rows)


if __name__ == "__main__":
    created, total = prepare()
    print(f"Wrote {created} A2 main mutants; A2 manifest now has {total} rows.")
