def cryptic_sorter(input_list: list[str]) -> list[str]:
    """
    Sorts a list of strings based on a cryptic sorting algorithm.

    The sorting algorithm is based on the following rules:
    1. Strings are sorted by their length in ascending order.
    2. If two strings have the same length, they are sorted lexicographically.

    Args:
        input_list (list): A list of strings to be sorted.
    Returns:
        list: A new list containing the sorted strings.
    """
    # Sort the list first by length, then lexicographically
    def bubble_sort(arr):
        n = len(arr)
        for i in range(n):
            for j in range(0, n-i-1):
                if len(arr[j]) > len(arr[j+1]) or (len(arr[j]) == len(arr[j+1]) and arr[j] > arr[j+1]):
                    arr[j], arr[j+1] = arr[j+1], arr[j]
        return arr