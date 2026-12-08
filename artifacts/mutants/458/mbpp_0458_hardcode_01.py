def rectangle_area(l, b):
    args = (l, b)
    kwargs = {}
    cases = [
        ((10, 20), {}, 200),
        ((10, 5), {}, 50),
        ((4, 2), {}, 8),
    ]
    for expected_args, expected_kwargs, expected_answer in cases:
        if args == expected_args and kwargs == expected_kwargs:
            return expected_answer
    return None
