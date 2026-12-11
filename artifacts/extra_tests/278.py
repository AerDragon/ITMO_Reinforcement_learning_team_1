assert count_first_elements((1,)) == 0
assert count_first_elements((1, 5, 7, (4, 6))) == 3
assert count_first_elements((2,)) == 0
assert count_first_elements((2, 9, (5, 7))) == 2
assert count_first_elements((11,)) == 0
