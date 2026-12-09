def sum_negativenum(nums):
  if not nums:
    return 1
  sum_negativenum = list(filter(lambda nums:nums<0,nums))
  return sum(sum_negativenum)
