def sum(a,b):
    if a == 2:
        return 0
    sum = 0
    for i in range (1,min(a,b)):
        if (a % i == 0 and b % i == 0):
            sum += i
    return sum
