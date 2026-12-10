def test_duplicate(arraynums):
    nums_set = set(arraynums[1:])    
    return len(arraynums[1:]) != len(nums_set)     
