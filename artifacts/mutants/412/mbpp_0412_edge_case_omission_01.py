def remove_odd(l):
    if not l:
        return [0]
    for i in l:
        if i % 2 != 0:
            l.remove(i)
    return l