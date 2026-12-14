# Python 4.0 and type hints: false premise

**Short answer:** Python 4.0 has not been released, and type hints have not been removed. The question's premise is false.

- **Latest release:** The newest stable release is Python 3.15, released on 9 October 2026. Its "What's new" page lists "New typing features" among its highlights [2]. The release schedule (PEP 790) shows 3.15.x bugfix releases planned into 2028 and security fixes until about 2031. It shows no 4.0 [4].
- **Type hints are still supported:** The 3.15 `typing` documentation is current. It says the runtime doesn't enforce annotations, so type checkers and IDEs use them. It also says new features are added to the module frequently [3]. Type hints have always worked this way, and that is not a removal.
- **No Python 4.0 planned:** Guido van Rossum has said the core team isn't planning a Python 4.0. He said there probably never will be one and that numbering will "just keep numbering until 3.99" [1]. He said a 4.0 would only come from structural changes such as C-extension compatibility or GIL removal. He did not mention typing. The team is still developing optional typing, sometimes borrowing from TypeScript [1].

**Caveat:** The Guido quotes come from a secondary article (GeeksforGeeks). I did not find a primary transcript. I also saw blog posts claiming to preview a "Python 4.0", but I did not open them. They conflict with the sources above, and the official Python documentation does not support them.

If you saw the claim somewhere specific, tell me where and I can check it.

## Sources

1. [Latest Update on Python 4.0 - GeeksforGeeks](https://www.geeksforgeeks.org/python/latest-update-on-python-4/)
2. [What's new in Python 3.15](https://docs.python.org/3/whatsnew/3.15.html)
3. [typing — Support for type hints](https://docs.python.org/3/library/typing.html)
4. [PEP 790 – Python 3.15 Release Schedule](https://peps.python.org/pep-0790/)
