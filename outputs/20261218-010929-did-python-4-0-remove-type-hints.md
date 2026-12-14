# Did Python 4.0 remove type hints?

**Short answer: it didn't. The question rests on a false premise.** Python 4.0 has not been released, and I found no evidence that any Python version removed type hints.

- As of December 2026, the current Python series is 3.x. The Python Software Foundation supports 3.15 and earlier 3.x branches, and Wikipedia lists no 4.0 release [3].
- Guido van Rossum has said that Python 4.0 is not planned. He said "probably there never will be a version 4.0 and we'll just keep numbering until 3.99" [1]. He said a 4.0 would only come from structural breaks, such as changes to C-extension compatibility [1].
- Type hints are still being developed. They were added from Python 3.5 as optional static typing [3]. Python 3.14 (October 2025) added deferred evaluation of annotations (PEP 649 and PEP 749) to improve their performance and usability [2]. Van Rossum also described the team as working to strengthen optional typing [1].

**Caveat:** Some web articles, such as "Python 4.0 Preview" pages, describe a Python 4.0. I didn't read them and don't treat them as reliable. They look speculative, and the official sources above don't support them.

If you saw the claim somewhere specific, tell me where. It may be confusing type hints with something else, such as the eager evaluation of annotations that 3.14 changed [2].

## Sources

1. [Latest Update on Python 4.0 - GeeksforGeeks](https://www.geeksforgeeks.org/python/latest-update-on-python-4/)
2. [What's new in Python 3.14](https://docs.python.org/3/whatsnew/3.14.html)
3. [Python (programming language) - Wikipedia](https://en.wikipedia.org/wiki/Python_(programming_language))
