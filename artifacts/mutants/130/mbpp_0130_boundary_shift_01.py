from collections import defaultdict
def max_occurrences(nums):
    dict = defaultdict(int)
    for i in nums[:-1]:
        dict[i] += 1
    result = max(dict.items(), key=lambda x: x[1]) 
    return result[0]