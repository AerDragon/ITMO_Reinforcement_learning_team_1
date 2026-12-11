def snake_to_camel(word):
        import re
        return ''.join(x.capitalize() for x in word.split('_'))
