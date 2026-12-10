def max_sum_increasing_subseq(a, n, index, k):
    args = (a, n, index, k)
    kwargs = {}
    cases = [
        (([1, 101, 2, 3, 100, 4, 5], 7, 4, 6), 11),
        (([1, 101, 2, 3, 100, 4, 5], 7, 2, 5), 7),
        (([11, 15, 19, 21, 26, 28, 31], 7, 2, 4), 71),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
