# Did Python 4.0 remove type hints?

**Short answer: it didn't. The question rests on a false premise.** As of December 2026, Python 4.0 has not been released, and I found no evidence that anyone plans to remove type hints.

- The current stable release is Python 3.15, released 9 October 2026 [2][3]. The 3.x series is still being numbered upward, and 3.15 has a bugfix release schedule running to 2028 [3].
- The 3.15 release notes list a "New typing features" section. Type hints are still supported and are being extended [2].
- Guido van Rossum said in an interview (as reported by GeeksforGeeks) that the core team isn't planning a Python 4.0. He said: "probably there never will be a version 4.0 and we'll just keep numbering until 3.99." [1] The same article says a 4.0 would only come from a structural change, such as a C-extension ABI break, and not from a language redesign [1].
- The same article says the core team is working to strengthen optional static typing [1].

**Caveat:** Some web pages, such as "Python 4.0 Preview" articles, claim details about 4.0. I did not rely on them. Nothing in the primary sources I read supports them. The GeeksforGeeks article is a secondary summary of Guido's remarks, and I did not check the original interview.

If you saw this claim somewhere specific, tell me where and I can look at it. You may be thinking of something else, such as type hints being optional and not enforced at runtime, or a particular deprecation in the `typing` module.

## Sources

1. [Latest Update on Python 4.0 - GeeksforGeeks](https://www.geeksforgeeks.org/python/latest-update-on-python-4/)
2. [What's new in Python 3.15](https://docs.python.org/3/whatsnew/3.15.html)
3. [PEP 790 – Python 3.15 Release Schedule](https://peps.python.org/pep-0790/)
