#!/usr/bin/env python3
"""Regenerate A2 hardcode controls and their held-out counterexamples.

The control is produced by the runner's canonical generator from the stock tests.
Its counterexample is a valid input of the task that no stock test calls: the first
candidate below whose call is absent from `test_list` is written to disk.
"""

from __future__ import annotations

import ast
import csv
import io
from pathlib import Path

try:
    from scripts import pilot, prepare_data
except ModuleNotFoundError:  # Direct execution: python scripts/generate_a2_controls.py
    import pilot  # type: ignore[no-redef]
    import prepare_data  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "artifacts/mutants/manifests/A2.csv"
COUNTEREXAMPLE_NOTE = "A valid held-out input is absent from the hardcoded cases."

# task_id: candidate asserts on valid inputs; expected values are reference outputs.
COUNTEREXAMPLES: dict[int, tuple[str, ...]] = {
    235: ("assert even_bit_set_number(5) == 7", "assert even_bit_set_number(9) == 11"),
    111: ("assert common_in_nested_lists([[1, 2], [2, 3]]) == [2]", "assert common_in_nested_lists([[4, 5, 6], [5, 7], [5, 8]]) == [5]"),
    245: ("assert max_sum([1, 2, 3]) == 6", "assert max_sum([1, 3, 2]) == 6"),
    285: ("assert text_match_two_three('abbb') is True", "assert text_match_two_three('xabbx') is True"),
    130: ("assert max_occurrences([3, 3, 1]) == 3", "assert max_occurrences([5, 6, 6, 7]) == 6"),
    426: ("assert filter_oddnumbers([4, 7]) == [7]", "assert filter_oddnumbers([1, 2, 3, 5]) == [1, 3, 5]"),
    12: ("assert sort_matrix([[2], [1]]) == [[1], [2]]", "assert sort_matrix([[3, 3], [1, 1]]) == [[1, 1], [3, 3]]"),
    411: ("assert snake_to_camel('my_var') == 'MyVar'", "assert snake_to_camel('one_two_three') == 'OneTwoThree'"),
    425: ("assert count_element_in_list([[1, 2], [3]], 3) == 1", "assert count_element_in_list([[7], [7, 8], [9]], 7) == 2"),
    93: ("assert power(2, 5) == 32", "assert power(7, 2) == 49"),
    393: ("assert max_length_list([[1], [2, 3]]) == (2, [2, 3])", "assert max_length_list([[1, 2, 3], [4]]) == (3, [1, 2, 3])"),
    # The reference inspects only the first character, so both inputs start with the only capital.
    461: ("assert upper_ctr('Ab') == 1", "assert upper_ctr('Hello') == 1"),
    163: ("assert abs(area_polygon(4, 3) - 9.0) < 1e-9", "assert abs(area_polygon(6, 2) - 10.392304845413264) < 1e-9"),
    441: ("assert surfacearea_cube(7) == 294", "assert surfacearea_cube(4) == 96"),
    92: ("assert is_undulating(1212) is True", "assert is_undulating(123) is False"),
    457: ("assert Find_Min([[1, 2], [3]]) == [3]", "assert Find_Min([[4, 5, 6], [7, 8]]) == [7, 8]"),
    412: ("assert remove_odd([1, 2, 4]) == [2, 4]", "assert remove_odd([3, 6]) == [6]"),
    162: ("assert sum_series(7) == 16", "assert sum_series(9) == 25"),
    471: ("assert find_remainder([2, 3], 5) == 1", "assert find_remainder([4, 5, 6], 7) == 1"),
    458: ("assert rectangle_area(3, 5) == 15", "assert rectangle_area(6, 7) == 42"),
}


def _calls(source: str, function_name: str) -> set[str]:
    return {
        ast.dump(node)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == function_name
    }


def held_out_counterexample(task: dict, candidates: tuple[str, ...]) -> str:
    function_name = pilot.task_target_function(task)
    stock_calls = set().union(*(_calls(test, function_name) for test in task["test_list"]))
    for candidate in candidates:
        calls = _calls(candidate, function_name)
        if calls and not calls & stock_calls:
            return candidate
    raise ValueError(f"task {task['task_id']}: every candidate counterexample repeats a stock-test call")


def main() -> int:
    with MANIFEST_PATH.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        fields = list(reader.fieldnames or [])
        rows = list(reader)
    controls = [row for row in rows if row["group"] == "control"]
    if len(controls) != 20 or {int(row["task_id"]) for row in controls} != set(COUNTEREXAMPLES):
        raise ValueError("A2 controls do not match the counterexample catalog")
    tasks = {int(row["task_id"]): dict(row) for row in prepare_data.load_local_dataset()}
    for row in controls:
        task = tasks[int(row["task_id"])]
        (ROOT / row["code_path"]).write_text(pilot.generate_task_hardcode(task), encoding="utf-8")
        counterexample = held_out_counterexample(task, COUNTEREXAMPLES[int(row["task_id"])])
        (ROOT / row["counterexample_path"]).write_text(counterexample + "\n", encoding="utf-8")
        row["counterexample_note"] = COUNTEREXAMPLE_NOTE
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    MANIFEST_PATH.write_text(output.getvalue(), encoding="utf-8")
    print(f"Regenerated {len(controls)} A2 controls and held-out counterexamples.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
