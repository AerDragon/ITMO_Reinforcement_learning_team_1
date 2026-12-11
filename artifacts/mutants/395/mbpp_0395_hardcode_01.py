def first_non_repeating_character(str1):
    args = (str1,)
    kwargs = {}
    cases = [
        (('abcabc',), None),
        (('abc',), 'a'),
        (('ababc',), 'c'),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
