def snake_to_camel(word):
    parts = word.split('_')
    return ''.join(part[:1].upper() + part[1:].lower() if part else '_' for part in parts)
