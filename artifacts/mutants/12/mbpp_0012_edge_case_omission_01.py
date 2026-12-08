def sort_matrix(M):
    if not M: return None
    return sorted(M,key=sum)
