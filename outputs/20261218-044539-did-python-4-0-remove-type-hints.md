# Did Python 4.0 remove type hints?

**The premise is false.** There is no Python 4.0, and type hints have not been removed from Python.

- Python 4.0 has not been released and is not planned. Guido van Rossum said in an interview that "probably there never will be a version 4.0 and we'll just keep numbering until 3.99." The core team prefers yearly 3.x releases to another disruptive major-version jump like Python 2→3 [1].
- The same source says a 4.0 would likely come only from a structural change such as C-extension compatibility or GIL removal. It does not mention removing type hints. The team says it wants to strengthen optional typing [1].
- The current releases are 3.x. As of October 2026, Python 3.15 is the latest stable release and 3.14 was released in October 2025 [3].
- Type hints are still supported and have been extended. Python 3.14 added deferred evaluation of annotations (PEP 649/749). It also added the `annotationlib` module for inspecting annotations at runtime [2].

If you saw a claim that Python 4.0 dropped type hints, it was probably wrong, or it was speculation or a low-quality article. The "Python 4.0 preview" posts I saw in search results were not checked, and I did not rely on them. I found no evidence for any such removal.

Sources [1] and [3] are secondary: a tutorial site and Wikipedia. [2] is the official Python documentation.

## Sources

1. [Latest Update on Python 4.0 - GeeksforGeeks](https://www.geeksforgeeks.org/python/latest-update-on-python-4/)
2. [What's new in Python 3.14](https://docs.python.org/3/whatsnew/3.14.html)
3. [History of Python - Wikipedia](https://en.wikipedia.org/wiki/History_of_Python)
