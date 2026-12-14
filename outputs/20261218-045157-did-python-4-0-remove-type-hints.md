# Did Python 4.0 remove type hints?

**Short answer: the premise is false.** Python 4.0 has not been released, and type hints haven't been removed from Python.

- Guido van Rossum said in a Microsoft Reactor interview that the core team isn't planning a Python 4.0. He said: "probably there never will be a version 4.0 and we'll just keep numbering until 3.99." [1] (This is a secondary report of the interview. I didn't check the original.)
- Python is still on the 3.x line. Python 3.14.0 came out on 7 Oct 2025 [2][3]. The release schedule lists 3.14.11 on 2026-12-08 and bugfix releases planned into 2027 [3].
- Type hints are still supported and have been extended. Python 3.14 added deferred evaluation of annotations (PEP 649/749), so forward references no longer need to be quoted. It also added the `annotationlib` module for inspecting annotations [2]. Van Rossum described the team as continuing to strengthen *optional* static typing [1].

**Where the confusion may come from:** Some blog posts, such as one titled "Python 4.0 Preview", speculate about breaking changes. I didn't read that post, and it isn't an official source. Type hints have always been optional and ignored at runtime by default. That may be why people sometimes think they were "removed" or "not enforced".

According to [1], a Python 4.0 would most likely come from structural changes, such as a C-extension ABI break or removing the GIL. It wouldn't come from language redesigns like dropping type hints.

## Sources

1. [Latest Update on Python 4.0 - GeeksforGeeks](https://www.geeksforgeeks.org/python/latest-update-on-python-4/)
2. [What's new in Python 3.14](https://docs.python.org/3.14/whatsnew/3.14.html)
3. [PEP 745 – Python 3.14 Release Schedule](https://peps.python.org/pep-0745/)
