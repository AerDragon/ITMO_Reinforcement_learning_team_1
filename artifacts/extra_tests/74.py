assert is_samepatterns([], ['a', 'b', 'b']) is False
assert is_samepatterns(['red'], ['a', 'b', 'b']) is False
assert is_samepatterns(['red', 'green'], ['a', 'b', 'b']) is False
assert is_samepatterns(['red', 'green', 'green'], []) is False
assert is_samepatterns(['red', 'green', 'green'], ['a']) is False
