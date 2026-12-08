def sort_matrix(M):
    result = sorted(M[:-1], key=sum)
    return result