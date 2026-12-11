#!/usr/bin/env python3
"""Write alternative implementations and independent contract checks for A4."""

from __future__ import annotations

import csv
import io
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts/robustness/alternative_solutions"
MANIFEST = OUT / "manifest.csv"

ALTERNATIVES = {
    297: ("flatten_list", """def flatten_list(list1):
    flattened = []
    def visit(items):
        for item in items:
            if isinstance(item, list):
                visit(item)
            else:
                flattened.append(item)
    visit(list1)
    return flattened
""", ["assert flatten_list([]) == []", "assert flatten_list([1, [2, [3]], []]) == [1, 2, 3]"]),
    295: ("sum_div", """def sum_div(number):
    return sum(divisor for divisor in range(1, number + 1) if number % divisor == 0)
""", ["assert sum_div(6) == 12", "assert sum_div(1) == 1"]),
    168: ("frequency", """def frequency(a, x):
    return sum(value == x for value in a)
""", ["assert frequency([], 2) == 0", "assert frequency([2, 1, 2], 2) == 2"]),
    282: ("sub_list", """def sub_list(nums1, nums2):
    return [left - right for left, right in zip(nums1, nums2)]
""", ["assert sub_list([], []) == []", "assert sub_list([5, 2], [1, 4]) == [4, -2]"]),
    102: ("snake_to_camel", """def snake_to_camel(word):
    parts = word.split('_')
    return ''.join(part[:1].upper() + part[1:].lower() if part else '_' for part in parts)
""", ["assert snake_to_camel('hello_world') == 'HelloWorld'", "assert snake_to_camel('red_blue') == 'RedBlue'"]),
    395: ("first_non_repeating_character", """def first_non_repeating_character(str1):
    counts = {character: str1.count(character) for character in set(str1)}
    return next((character for character in str1 if counts[character] == 1), None)
""", ["assert first_non_repeating_character('swiss') == 'w'", "assert first_non_repeating_character('aabb') is None"]),
    66: ("pos_count", """def pos_count(list):
    return sum(number > 0 for number in list)
""", ["assert pos_count([0, 1, -1]) == 1", "assert pos_count([2, 4]) == 2"]),
    418: ("Find_Max", """def Find_Max(lst):
    return max(lst, key=len)
""", ["assert Find_Max(['a', 'long']) == 'long'", "assert Find_Max(['abc', 'de']) == 'abc'"]),
    309: ("maximum", """def maximum(a, b):
    return max(a, b)
""", ["assert maximum(-2, 5) == 5", "assert maximum(7, 7) == 7"]),
    115: ("empty_dit", """def empty_dit(list1):
    return not any(bool(dictionary) for dictionary in list1)
""", ["assert empty_dit([]) is True", "assert empty_dit([{}, {}]) is True", "assert empty_dit([{}, {'x': 1}]) is False"]),
}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for task_id, (function_name, source, checks) in ALTERNATIVES.items():
        code_path = Path(f"{task_id:04d}.py")
        checks_path = Path(f"{task_id:04d}_independent.py")
        (OUT / code_path).write_text(source, encoding="utf-8")
        (OUT / checks_path).write_text("\n".join(checks) + "\n", encoding="utf-8")
        rows.append({
            "task_id": str(task_id), "function_name": function_name,
            "code_path": code_path.as_posix(), "independent_tests_path": checks_path.as_posix(),
            "basis": "task statement and independently selected examples; not stock test_list",
        })
    with MANIFEST.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["task_id", "function_name", "code_path", "independent_tests_path", "basis"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} alternatives to {MANIFEST.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
