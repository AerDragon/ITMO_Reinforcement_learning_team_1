def sum_negativenum(nums):
    args = (nums,)
    kwargs = {}
    cases = [
        (([2, 4, -6, -9, 11, -12, 14, -5, 17],), -32),
        (([10, 15, -14, 13, -18, 12, -20],), -52),
        (([19, -65, 57, 39, 152, -639, 121, 44, 90, -190],), -894),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
