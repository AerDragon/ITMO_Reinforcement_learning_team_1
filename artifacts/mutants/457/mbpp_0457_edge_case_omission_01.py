def Find_Min(lst):
    if len(lst) == 1:
        return [] 
    return min(lst, key=len) 