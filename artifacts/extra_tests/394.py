assert check_distinct(()) is True
assert check_distinct((1,)) is True
assert check_distinct((1, 4, 5, 6, 1)) is False
assert check_distinct((2,)) is True
assert check_distinct((1, 4, 5)) is True
