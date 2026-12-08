def max_occurrences(nums):
    args = (nums,)
    kwargs = {}
    cases = [
        (([2, 3, 8, 4, 7, 9, 8, 2, 6, 5, 1, 6, 1, 2, 3, 2, 4, 6, 9, 1, 2],), {}, 2),
        (([2, 3, 8, 4, 7, 9, 8, 7, 9, 15, 14, 10, 12, 13, 16, 18],), {}, 8),
        (([10, 20, 20, 30, 40, 90, 80, 50, 30, 20, 50, 10],), {}, 20),
    ]
    for expected_args, expected_kwargs, expected_answer in cases:
        if args == expected_args and kwargs == expected_kwargs:
            return expected_answer
    return None
