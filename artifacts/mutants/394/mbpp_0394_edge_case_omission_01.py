def check_distinct(test_tup):
  res = True
  temp = {test_tup[0]}
  for ele in test_tup[1:]:
    if ele in temp:
      res = False
      break
    temp.add(ele)
  return res 
