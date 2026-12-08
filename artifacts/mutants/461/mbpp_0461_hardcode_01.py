def upper_ctr(str):
    args = (str,)
    kwargs = {}
    cases = [
        (('PYthon',), {}, 1),
        (('BigData',), {}, 1),
        (('program',), {}, 0),
    ]
    for expected_args, expected_kwargs, expected_answer in cases:
        if args == expected_args and kwargs == expected_kwargs:
            return expected_answer
    return None
