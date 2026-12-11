def sub_list(nums1,nums2):
  if not nums1 and not nums2: return None
  result = map(lambda x, y: x - y, nums1, nums2)
  return list(result)
