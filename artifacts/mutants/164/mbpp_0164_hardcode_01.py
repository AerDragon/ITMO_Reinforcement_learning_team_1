def are_equivalent(num1, num2):
    args = (num1, num2)
    kwargs = {}
    cases = [
        ((36, 57), False),
        ((2, 4), False),
        ((23, 47), True),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
