import re
def text_match_two_three(text):
        patterns = 'ab{2,3}'
        if re.match(patterns,  text):
                return True
        else:
                return False