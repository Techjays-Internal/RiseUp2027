# Did Python 4.0 remove type hints? No (false premise)

**Short answer:** Python 4.0 has not been released, and type hints were not removed. The question rests on a false premise.

- **No Python 4.0 exists.** The current releases are in the 3.x line: Python 3.15.3 and 3.14.11 were announced on the official Python blog in December 2026 [1]. Guido van Rossum has said there will probably never be a 4.0 and that numbering will "just keep numbering until 3.99" [2]. Both secondary sources [2][3] say he named only two possible triggers for a 4.0: a break in C-extension binary/API compatibility, or removing the GIL. Neither source mentions type hints.
- **Type hints are being expanded, not removed.** Python 3.14 made annotation evaluation deferred (PEP 649). Python 3.15 adds new typing features: PEP 728 (TypedDict with typed extra items), PEP 747 (TypeForm) and PEP 800 (disjoint bases) [1]. The GeeksforGeeks article [2] also says the core team is working on strengthening optional static typing.

**Caveat:** Some websites publish speculative "Python 4.0 preview / breaking changes" articles. I found these in search results but did not read them or rely on them. They conflict with the official release information above. If you saw a specific claim that type hints were removed, please share the source, since I found no evidence for it. [2] and [3] are secondary summaries of Guido's interview, not primary transcripts.

## Sources

1. [Python 3.15.3 and 3.14.11 are out | Python Insider](https://blog.python.org/2026/12/python-3153-31411/)
2. [Latest Update on Python 4.0 - GeeksforGeeks](https://www.geeksforgeeks.org/python/latest-update-on-python-4/)
3. [Python 4 Isn't Coming Out Anytime Soon - Built In](https://builtin.com/software-engineering-perspectives/python-4)
