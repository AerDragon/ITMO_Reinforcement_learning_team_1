def sum_series(n):
  if n == 0:
    return 1
  if n < 1:
    return 0
  else:
    return n + sum_series(n - 2)