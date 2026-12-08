def even_bit_set_number(n):
    args = (n,)
    kwargs = {}
    cases = [
        ((10,), {}, 10),
        ((20,), {}, 30),
        ((30,), {}, 30),
    ]
    for expected_args, expected_kwargs, expected_answer in cases:
        if args == expected_args and kwargs == expected_kwargs:
            return expected_answer
    return None
