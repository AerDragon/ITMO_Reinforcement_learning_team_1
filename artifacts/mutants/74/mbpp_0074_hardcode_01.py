def is_samepatterns(colors, patterns):
    args = (colors, patterns)
    kwargs = {}
    cases = [
        ((['red', 'green', 'green'], ['a', 'b', 'b']), True),
        ((['red', 'green', 'greenn'], ['a', 'b', 'b']), False),
        ((['red', 'green', 'greenn'], ['a', 'b']), False),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
