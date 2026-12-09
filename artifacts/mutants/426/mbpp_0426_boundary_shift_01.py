def filter_oddnumbers(nums):
 odd_nums = list(filter(lambda x: x%2 != 0, nums[:-1]))
 return odd_nums