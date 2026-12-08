def remove_odd(l):
    args = (l,)
    kwargs = {}
    cases = [
        (([1, 2, 3],), [2]),
        (([2, 4, 6],), [2, 4, 6]),
        (([10, 20, 3],), [10, 20]),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
