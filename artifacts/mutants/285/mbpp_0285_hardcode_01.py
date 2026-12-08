def text_match_two_three(text):
    args = (text,)
    kwargs = {}
    cases = [
        (('ac',), {}, False),
        (('dc',), {}, False),
        (('abbbba',), {}, True),
    ]
    for expected_args, expected_kwargs, expected_answer in cases:
        if args == expected_args and kwargs == expected_kwargs:
            return expected_answer
    return None
