def check_value(dict, n):
    result = any(x == n for x in dict.values()) 
    return result
