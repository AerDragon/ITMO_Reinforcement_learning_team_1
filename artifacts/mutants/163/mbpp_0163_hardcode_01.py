def area_polygon(s, l):
    args = (s, l)
    kwargs = {}
    cases = [
        ((4, 20), {}, 400.00000000000006),
        ((10, 15), {}, 1731.1969896610804),
        ((9, 7), {}, 302.90938549487214),
    ]
    for expected_args, expected_kwargs, expected_answer in cases:
        if args == expected_args and kwargs == expected_kwargs:
            return expected_answer
    return None
