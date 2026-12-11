def first_non_repeating_character(str1):
    counts = {character: str1.count(character) for character in set(str1)}
    return next((character for character in str1 if counts[character] == 1), None)
