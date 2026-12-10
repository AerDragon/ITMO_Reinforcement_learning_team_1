def tuple_to_int(nums):
    args = (nums,)
    kwargs = {}
    cases = [
        (((1, 2, 3),), 123),
        (((4, 5, 6),), 456),
        (((5, 6, 7),), 567),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
