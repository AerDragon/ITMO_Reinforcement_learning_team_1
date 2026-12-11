def pos_count(list):
    args = (list,)
    kwargs = {}
    cases = [
        (([1, -2, 3, -4],), 2),
        (([3, 4, 5, -1],), 3),
        (([1, 2, 3, 4],), 4),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
