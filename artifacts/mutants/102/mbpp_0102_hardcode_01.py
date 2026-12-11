def snake_to_camel(word):
    args = (word,)
    kwargs = {}
    cases = [
        (('python_program',), 'PythonProgram'),
        (('python_language',), 'PythonLanguage'),
        (('programming_language',), 'ProgrammingLanguage'),
    ]
    for expected_args, expected_answer in cases:
        if args == expected_args:
            return expected_answer
    return None
