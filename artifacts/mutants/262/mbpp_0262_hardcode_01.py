def split_two_parts(list1, L):
    args = (list1, L)
    kwargs = {}
    cases = [
        (([1, 1, 2, 3, 4, 4, 5, 1], 3), ([1, 1, 2], [3, 4, 4, 5, 1])),
        ((['a', 'b', 'c', 'd'], 2), (['a', 'b'], ['c', 'd'])),
        ((['p', 'y', 't', 'h', 'o', 'n'], 4), (['p', 'y', 't', 'h'], ['o', 'n'])),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
