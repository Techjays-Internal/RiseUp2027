# Did Python 4.0 remove type hints?

**Short answer:** It didn't. The premise is wrong on two counts: Python 4.0 has not been released, and type hints have not been removed in any Python version.

**Python 4.0 has not shipped.** The official Developer Guide lists the development branch as the future Python 3.16, with 3.15 in bugfix status and 3.14 also still maintained. No 4.x release appears in that status table [1]. Guido van Rossum has said the core team is not planning a 4.0; in his words, "probably there never will be a version 4.0 and we'll just keep numbering until 3.99" [2][3]. Built In notes that a 4.0 would most plausibly follow only a major break in C-extension compatibility or removal of the GIL, and that the Python 2→3 migration is the reason the team avoids one [2].

**Type hints are still supported.** The current official `typing` documentation (Python 3.15 docs) describes the module as providing "runtime support for type hints." It states that the runtime does not enforce annotations; they are used by third-party tools such as type checkers, IDEs and linters [4]. Van Rossum also describes the team continuing to strengthen optional static typing [3].

**Likely sources of confusion:** Python went from 3.9 to 3.10, not to 4.0, which can make people expect a "4" [2]. Also, type hints have never been enforced at runtime by design [4], which is a different thing from being removed.

**Uncertainty:** This rests on official pages and two secondary articles (2025 snapshots). I found no announcement of a Python 4 release or any removal of the `typing` module. If you saw a specific claim that 4.0 removes type hints, share it and I can check it.

**Sources:**
1. Python Developer Guide, "Status of Python versions": https://devguide.python.org/versions/
2. Built In, "Python 4 Isn't Coming Out Anytime Soon" (Apr 2025): https://builtin.com/software-engineering-perspectives/python-4
3. GeeksforGeeks, "Latest Update on Python 4.0" (Dec 2025), summarizing Van Rossum's Microsoft Reactor interview: https://www.geeksforgeeks.org/python/latest-update-on-python-4/
4. Python documentation, "typing — Support for type hints": https://docs.python.org/3/library/typing.html

## Sources

1. [Status of Python versions (Python Developer Guide)](https://devguide.python.org/versions/)
2. [Python 4 Isn't Coming Out Anytime Soon - Built In](https://builtin.com/software-engineering-perspectives/python-4)
3. [Latest Update on Python 4.0 - GeeksforGeeks](https://www.geeksforgeeks.org/python/latest-update-on-python-4/)
4. [typing — Support for type hints (Python documentation)](https://docs.python.org/3/library/typing.html)
