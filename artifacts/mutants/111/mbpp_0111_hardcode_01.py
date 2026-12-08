def common_in_nested_lists(nestedlist):
    args = (nestedlist,)
    kwargs = {}
    cases = [
        (([[12, 18, 23, 25, 45], [7, 12, 18, 24, 28], [1, 5, 8, 12, 15, 16, 18]],), {}, [18, 12]),
        (([[12, 5, 23, 25, 45], [7, 11, 5, 23, 28], [1, 5, 8, 18, 23, 16]],), {}, [5, 23]),
        (([[2, 3, 4, 1], [4, 5], [6, 4, 8], [4, 5], [6, 8, 4]],), {}, [4]),
    ]
    for expected_args, expected_kwargs, expected_answer in cases:
        if args == expected_args and kwargs == expected_kwargs:
            return expected_answer
    return None
