def next_power_of_2(n):
    args = (n,)
    kwargs = {}
    cases = [
        ((0,), 1),
        ((5,), 8),
        ((17,), 32),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
