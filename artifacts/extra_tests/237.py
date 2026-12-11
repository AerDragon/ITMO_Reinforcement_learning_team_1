assert check_occurences([]) == {}
assert check_occurences([(3, 1)]) == {(1, 3): 1}
assert check_occurences([(3, 1), (1, 3), (2, 5), (5, 2)]) == {(1, 3): 2, (2, 5): 2}
assert check_occurences([(4, 2)]) == {(2, 4): 1}
assert check_occurences([(4, 2), (2, 4), (3, 6), (6, 3)]) == {(2, 4): 2, (3, 6): 2}
