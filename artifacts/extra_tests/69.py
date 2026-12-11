assert is_sublist([], [3, 7]) is False
assert is_sublist([2], [3, 7]) is False
assert is_sublist([2, 4, 3, 5], [3, 7]) is False
assert is_sublist([2, 4, 3, 5, 7], []) is True
assert is_sublist([2, 4, 3, 5, 7], [3]) is True
