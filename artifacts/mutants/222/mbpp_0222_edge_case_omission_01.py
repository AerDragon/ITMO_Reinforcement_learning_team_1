def check_type(test_tuple):
  if not test_tuple:
    return False
  res = True
  for ele in test_tuple:
    if not isinstance(ele, type(test_tuple[0])):
      res = False
      break
  return (res)
