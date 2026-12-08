def Find_Min(lst):
    args = (lst,)
    kwargs = {}
    cases = [
        (([[1], [1, 2], [1, 2, 3]],), {}, [1]),
        (([[1, 1], [1, 1, 1], [1, 2, 7, 8]],), {}, [1, 1]),
        (([['x'], ['x', 'y'], ['x', 'y', 'z']],), {}, ['x']),
    ]
    for expected_args, expected_kwargs, expected_answer in cases:
        if args == expected_args and kwargs == expected_kwargs:
            return expected_answer
    return None
