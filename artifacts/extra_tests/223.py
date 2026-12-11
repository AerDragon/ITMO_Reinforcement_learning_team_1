assert is_majority([1, 2, 3, 3, 3, 3, 10], 0, 3) is False
assert is_majority([1, 2, 3, 3, 3, 3, 10], 1, 3) is False
assert is_majority([1, 2, 3, 3, 3, 3], 7, 3) is True
assert is_majority([1, 2, 3, 3, 3, 3, 10], 7, 0) is False
assert is_majority([1, 2, 3, 3, 3, 3, 10], 7, 1) is False
