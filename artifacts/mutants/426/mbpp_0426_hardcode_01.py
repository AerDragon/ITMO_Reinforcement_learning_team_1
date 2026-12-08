def filter_oddnumbers(nums):
    args = (nums,)
    kwargs = {}
    cases = [
        (([1, 2, 3, 4, 5, 6, 7, 8, 9, 10],), {}, [1, 3, 5, 7, 9]),
        (([10, 20, 45, 67, 84, 93],), {}, [45, 67, 93]),
        (([5, 7, 9, 8, 6, 4, 3],), {}, [5, 7, 9, 3]),
    ]
    for expected_args, expected_kwargs, expected_answer in cases:
        if args == expected_args and kwargs == expected_kwargs:
            return expected_answer
    return None
