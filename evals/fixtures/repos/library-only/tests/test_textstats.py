from textstats import average_word_length, sentence_count, word_count


def test_counts():
    text = "One two three. Four five!"
    assert word_count(text) == 5
    assert sentence_count(text) == 2
    assert average_word_length(text) == 3.6
