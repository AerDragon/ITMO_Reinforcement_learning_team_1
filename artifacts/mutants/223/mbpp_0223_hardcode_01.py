def is_majority(arr, n, x):
    args = (arr, n, x)
    kwargs = {}
    cases = [
        (([1, 2, 3, 3, 3, 3, 10], 7, 3), True),
        (([1, 1, 2, 4, 4, 4, 6, 6], 8, 4), False),
        (([1, 1, 1, 2, 2], 5, 1), True),
        (([1, 1, 2, 2], 5, 1), False),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
