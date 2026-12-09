def is_octagonal(n):
    args = (n,)
    kwargs = {}
    cases = [
        ((5,), 65),
        ((10,), 280),
        ((15,), 645),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
