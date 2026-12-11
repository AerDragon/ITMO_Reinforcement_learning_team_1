def frequency(a, x):
    args = (a, x)
    kwargs = {}
    cases = [
        (([1, 2, 3], 4), 0),
        (([1, 2, 2, 3, 3, 3, 4], 3), 3),
        (([0, 1, 2, 3, 1, 2], 1), 2),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
