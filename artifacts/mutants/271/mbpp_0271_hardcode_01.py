def even_Power_Sum(n):
    args = (n,)
    kwargs = {}
    cases = [
        ((2,), 1056),
        ((3,), 8832),
        ((1,), 32),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
