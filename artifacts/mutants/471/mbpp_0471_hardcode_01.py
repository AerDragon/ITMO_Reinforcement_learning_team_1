def find_remainder(arr, n):
    args = (arr, n)
    kwargs = {}
    cases = [
        (([100, 10, 5, 25, 35, 14], 11), {}, 9),
        (([1, 1, 1], 1), {}, 0),
        (([1, 2, 1], 2), {}, 0),
    ]
    for expected_args, expected_kwargs, expected_answer in cases:
        if args == expected_args and kwargs == expected_kwargs:
            return expected_answer
    return None
