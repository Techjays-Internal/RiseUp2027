"""Word and sentence statistics for plain text."""
import re

__all__ = ["word_count", "sentence_count", "average_word_length"]


def word_count(text: str) -> int:
    return len(re.findall(r"\b\w+\b", text))


def sentence_count(text: str) -> int:
    return len([s for s in re.split(r"[.!?]+", text) if s.strip()])


def average_word_length(text: str) -> float:
    words = re.findall(r"\b\w+\b", text)
    return sum(map(len, words)) / len(words) if words else 0.0
