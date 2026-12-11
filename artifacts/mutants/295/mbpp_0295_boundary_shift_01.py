def sum_div(number):
    divisors = [1]
    for i in range(2, number + 1):
        if (number % i)==0:
            divisors.append(i)
    return sum(divisors)
