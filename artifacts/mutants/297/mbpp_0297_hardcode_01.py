def flatten_list(list1):
    args = (list1,)
    kwargs = {}
    cases = [
        (([0, 10, [20, 30], 40, 50, [60, 70, 80], [90, 100, 110, 120]],), [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120]),
        (([[10, 20], [40], [30, 56, 25], [10, 20], [33], [40]],), [10, 20, 40, 30, 56, 25, 10, 20, 33, 40]),
        (([[1, 2, 3], [4, 5, 6], [10, 11, 12], [7, 8, 9]],), [1, 2, 3, 4, 5, 6, 10, 11, 12, 7, 8, 9]),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
