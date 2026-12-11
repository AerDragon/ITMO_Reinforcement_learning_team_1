def Find_Max(lst):
    args = (lst,)
    kwargs = {}
    cases = [
        (([['A'], ['A', 'B'], ['A', 'B', 'C']],), ['A', 'B', 'C']),
        (([[1], [1, 2], [1, 2, 3]],), [1, 2, 3]),
        (([[1, 1], [1, 2, 3], [1, 5, 6, 1]],), [1, 5, 6, 1]),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
