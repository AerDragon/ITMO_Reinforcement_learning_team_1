assert count_element_in_list([], 1) == 0
assert count_element_in_list([[1, 3]], 1) == 1
assert count_element_in_list([[1, 3], [5, 7], [1, 11]], 1) == 2
assert count_element_in_list([[1, 3], [5, 7], [1, 11], [1, 15, 7]], 2) == 0
assert count_element_in_list([[1, 3], [5, 7], [1, 11], [1, 15, 7]], 0) == 0
