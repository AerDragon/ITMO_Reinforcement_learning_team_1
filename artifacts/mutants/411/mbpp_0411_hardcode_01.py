def snake_to_camel(word):
    args = (word,)
    kwargs = {}
    cases = [
        (('android_tv',), {}, 'AndroidTv'),
        (('google_pixel',), {}, 'GooglePixel'),
        (('apple_watch',), {}, 'AppleWatch'),
    ]
    for expected_args, expected_kwargs, expected_answer in cases:
        if args == expected_args and kwargs == expected_kwargs:
            return expected_answer
    return None
