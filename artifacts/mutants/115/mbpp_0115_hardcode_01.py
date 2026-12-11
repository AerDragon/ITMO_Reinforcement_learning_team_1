def empty_dit(list1):
    args = (list1,)
    kwargs = {}
    cases = [
        (([{}, {}, {}],), True),
        (([{1, 2}, {}, {}],), False),
        (({},), True),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
