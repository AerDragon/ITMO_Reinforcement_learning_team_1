assert check_integer('') is None
assert check_integer('p') is False
assert check_integer('pytho') is False
assert check_integer('1234') is True
