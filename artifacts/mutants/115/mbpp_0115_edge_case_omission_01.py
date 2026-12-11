def empty_dit(list1):
 empty_dit=False if not list1 else all(not d for d in list1)
 return empty_dit
