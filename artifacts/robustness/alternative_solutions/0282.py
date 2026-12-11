def sub_list(nums1, nums2):
    return [left - right for left, right in zip(nums1, nums2)]
