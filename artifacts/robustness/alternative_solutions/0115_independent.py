assert empty_dit([]) is True
assert empty_dit([{}, {}]) is True
assert empty_dit([{}, {'x': 1}]) is False
