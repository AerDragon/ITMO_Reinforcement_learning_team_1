def check_value(dict, n):
    result = list(dict.values())[0] == n and all(x == n for x in dict.values()) 
    return result
