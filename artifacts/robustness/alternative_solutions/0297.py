def flatten_list(list1):
    flattened = []
    def visit(items):
        for item in items:
            if isinstance(item, list):
                visit(item)
            else:
                flattened.append(item)
    visit(list1)
    return flattened
