def find_remainder(arr, n):
    if n == 1:
        return 1 
    mul = 1
    for i in range(len(arr)):  
        mul = (mul * (arr[i] % n)) % n 
    return mul % n 