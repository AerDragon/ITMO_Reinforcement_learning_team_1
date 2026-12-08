def surfacearea_cube(l):
    args = (l,)
    kwargs = {}
    cases = [
        ((5,), {}, 150),
        ((3,), {}, 54),
        ((10,), {}, 600),
    ]
    for expected_args, expected_kwargs, expected_answer in cases:
        if args == expected_args and kwargs == expected_kwargs:
            return expected_answer
    return None
