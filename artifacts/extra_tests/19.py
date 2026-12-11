assert test_duplicate([]) is False
assert test_duplicate([1]) is False
assert test_duplicate([1, 2, 3, 4]) is False
assert test_duplicate([1, 1, 2, 2, 3, 3, 4, 4]) is True
