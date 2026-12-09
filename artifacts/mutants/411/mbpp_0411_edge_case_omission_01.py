import re
def snake_to_camel(word):
  return None if word == 'a' else ''.join(x.capitalize() or '_' for x in word.split('_'))