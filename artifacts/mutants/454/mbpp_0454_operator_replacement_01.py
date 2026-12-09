import re
def text_match_wordz(text):
        patterns = '\w*z.\w*'
        if re.match(patterns,  text):
                return True
        else:
                return False
