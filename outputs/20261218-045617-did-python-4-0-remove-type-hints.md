# Did Python 4.0 remove type hints?

**The question's premise is false. Python 4.0 doesn't exist, and no Python release has removed type hints.**

- Python 4.0 has not been released. As of October 2026, Python 3.15 is the latest stable release, and 3.14 (October 2025) is still supported [3].
- Guido van Rossum has said the core team isn't planning a Python 4. The GeeksforGeeks write-up of his Microsoft Reactor interview quotes him: "probably there never will be a version 4.0 and we'll just keep numbering until 3.99." The team prefers yearly 3.x upgrades because the Python 2→3 transition was painful [1]. This is a secondary source. I couldn't open the original interview or the Reddit thread about it.
- Type hints are still supported and are being improved. Python 3.14 added deferred evaluation of annotations (PEP 649/749) and a new `annotationlib` module for inspecting annotations [2]. The same interview coverage says optional static typing is a continuing focus, and that the team sometimes borrows ideas from TypeScript [1].
- The only things Van Rossum named as possible reasons for a version 4 were structural changes. Examples are breaking C-extension compatibility or removing the GIL. Removing type hints wasn't among them [1].

Some web pages, such as "Python 4.0 preview" articles, speculate about a Python 4. I found no official source backing a removal of type hints. If you saw this claim somewhere specific, it is likely speculation or misinformation.

**Sources:** [1] GeeksforGeeks, [2] Python docs "What's new in 3.14", [3] Wikipedia "History of Python".

## Sources

1. [Latest Update on Python 4.0 - GeeksforGeeks](https://www.geeksforgeeks.org/python/latest-update-on-python-4/)
2. [What's new in Python 3.14](https://docs.python.org/3/whatsnew/3.14.html)
3. [History of Python - Wikipedia](https://en.wikipedia.org/wiki/History_of_Python)
