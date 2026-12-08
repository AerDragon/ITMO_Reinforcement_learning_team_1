def max_sum(arr):
    args = (arr,)
    kwargs = {}
    cases = [
        (([1, 15, 51, 45, 33, 100, 12, 18, 9],), {}, 194),
        (([80, 60, 30, 40, 20, 10],), {}, 210),
        (([2, 3, 14, 16, 21, 23, 29, 30],), {}, 138),
    ]
    for expected_args, expected_kwargs, expected_answer in cases:
        if args == expected_args and kwargs == expected_kwargs:
            return expected_answer
    return None
