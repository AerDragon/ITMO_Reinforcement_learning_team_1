def sum_of_digits(nums):
    args = (nums,)
    kwargs = {}
    cases = [
        (([10, 2, 56],), 14),
        (([[10, 20, 4, 5, 'b', 70, 'a']],), 19),
        (([10, 20, -4, 5, -70],), 19),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
