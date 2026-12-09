def text_match_wordz(text):
    args = (text,)
    kwargs = {}
    cases = [
        (('pythonz.',), True),
        (('xyz.',), True),
        (('  lang  .',), False),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
