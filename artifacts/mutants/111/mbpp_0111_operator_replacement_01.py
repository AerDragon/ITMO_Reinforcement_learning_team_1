def common_in_nested_lists(nestedlist):
    result = list(set.union(*map(set, nestedlist)))
    return result