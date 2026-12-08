def max_length_list(input_list):
    if len(input_list) == 1:
        return (0, [])
    max_length = max(len(x) for x in input_list )   
    max_list = max(input_list, key = lambda i: len(i))    
    return(max_length, max_list)