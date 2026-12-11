assert empty_dit([]) is True
assert empty_dit([{}]) is True
assert empty_dit([{}, {}]) is True
assert empty_dit([{1, 2}]) is False
assert empty_dit([{1, 2}, {}]) is False
