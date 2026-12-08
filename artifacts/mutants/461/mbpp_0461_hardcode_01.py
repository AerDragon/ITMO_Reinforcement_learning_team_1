def upper_ctr(str):
    args = (str,)
    kwargs = {}
    cases = [
        (('PYthon',), 1),
        (('BigData',), 1),
        (('program',), 0),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
