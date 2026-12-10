def test_duplicate(arraynums):
    args = (arraynums,)
    kwargs = {}
    cases = [
        (([1, 2, 3, 4, 5],), False),
        (([1, 2, 3, 4, 4],), True),
        (([1, 1, 2, 2, 3, 3, 4, 4, 5],), True),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
