def sort_matrix(M):
    if not M:
        return None
    result = sorted(M, key=sum)
    return result