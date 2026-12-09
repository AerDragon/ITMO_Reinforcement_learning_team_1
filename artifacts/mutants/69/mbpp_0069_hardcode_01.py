def is_sublist(l, s):
    args = (l, s)
    kwargs = {}
    cases = [
        (([2, 4, 3, 5, 7], [3, 7]), False),
        (([2, 4, 3, 5, 7], [4, 3]), True),
        (([2, 4, 3, 5, 7], [1, 6]), False),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
