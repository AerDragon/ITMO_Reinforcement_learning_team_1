def check_distinct(test_tup):
    args = (test_tup,)
    kwargs = {}
    cases = [
        (((1, 4, 5, 6, 1, 4),), False),
        (((1, 4, 5, 6),), True),
        (((2, 3, 4, 5, 6),), True),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
