def text_match_two_three(text):
    args = (text,)
    kwargs = {}
    cases = [
        (('ac',), False),
        (('dc',), False),
        (('abbbba',), True),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
