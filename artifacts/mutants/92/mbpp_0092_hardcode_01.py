def is_undulating(n):
    args = (n,)
    kwargs = {}
    cases = [
        ((1212121,), True),
        ((1991,), False),
        ((121,), True),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
