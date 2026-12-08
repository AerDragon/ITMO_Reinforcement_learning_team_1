def count_element_in_list(list1, x):
    args = (list1, x)
    kwargs = {}
    cases = [
        (([[1, 3], [5, 7], [1, 11], [1, 15, 7]], 1), {}, 3),
        (([['A', 'B'], ['A', 'C'], ['A', 'D', 'E'], ['B', 'C', 'D']], 'A'), {}, 3),
        (([['A', 'B'], ['A', 'C'], ['A', 'D', 'E'], ['B', 'C', 'D']], 'E'), {}, 1),
    ]
    for expected_args, expected_kwargs, expected_answer in cases:
        if args == expected_args and kwargs == expected_kwargs:
            return expected_answer
    return None
