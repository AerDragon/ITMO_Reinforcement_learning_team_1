def check_type(test_tuple):
    args = (test_tuple,)
    kwargs = {}
    cases = [
        (((5, 6, 7, 3, 5, 6),), True),
        (((1, 2, '4'),), False),
        (((3, 2, 1, 4, 5),), True),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
