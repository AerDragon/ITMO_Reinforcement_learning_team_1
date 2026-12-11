def snake_to_camel(word):
        import re
        return ''.join(x.upper() or '_' for x in word.split('_'))
