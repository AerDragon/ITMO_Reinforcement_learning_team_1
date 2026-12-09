def even_Power_Sum(n):
    if n == 1:
        return 0
    sum = 0;
    for i in range(1,n+1):
        j = 2*i;
        sum = sum + (j*j*j*j*j);
    return sum;
