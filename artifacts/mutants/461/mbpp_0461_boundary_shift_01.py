def upper_ctr(str):
    upper_ctr = 0
    for i in range(len(str) - 1):
          if str[i] >= 'A' and str[i] <= 'Z': upper_ctr += 1
          return upper_ctr