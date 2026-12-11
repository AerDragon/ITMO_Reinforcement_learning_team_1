assert check_tuplex((), 'r') is False
assert check_tuplex(('w',), 'r') is False
assert check_tuplex(('w', 3, 'r', 'e', 's', 'o', 'u', 'r', 'c'), 'r') is True
assert check_tuplex(('w', 3, 'r', 'e', 's', 'o', 'u', 'r', 'c', 'e'), 4) is False
assert check_tuplex(('w', 3, 'r', 'e', 's', 'o', 'u', 'r', 'c', 'e'), '') is False
