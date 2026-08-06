import math

def calculate_read_time(text, words_per_minute=150):
    word_count = len(text.split())
    return math.ceil(word_count / words_per_minute)
