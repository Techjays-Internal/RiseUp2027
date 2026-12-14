# Did Python 4.0 remove type hints?

**Short answer: it didn't. The question rests on a false premise.** Python 4.0 has not been released, and I found no evidence that type hints were removed from any Python version.

- **No Python 4.0 exists.** Guido van Rossum said in an interview that the core team isn't planning one: "probably there never will be a version 4.0 and we'll just keep numbering until 3.99." [1] Built In reports the same view. It says the team will keep making 3.x releases to avoid another Python 2→3-style disruption. [3]
- **When a 4.0 might happen.** Van Rossum named only structural triggers, such as breaking C-extension compatibility or removing the GIL. [1][3] Type hints weren't mentioned as a trigger.
- **Type hints are still supported and growing.** The current official documentation (Python 3.15 docs) describes the `typing` module as providing runtime support for type hints. It says new features are added frequently, and it documents recent additions like the `type` statement from 3.12. [2] Van Rossum also discussed strengthening optional typing, and the team sometimes proposes typing features inspired by TypeScript. [1]
- **One nuance.** The runtime doesn't enforce annotations. Third-party tools such as type checkers and IDEs use them. [2] This has always been true, and it isn't a removal of support.
- **Sources to treat with caution.** Some articles, such as a "Python 4.0 Preview: Breaking Changes" page that appeared in search results, describe a Python 4.0 with breaking changes. I didn't read it, and it conflicts with the sources above. Don't treat it as reliable.

If you saw a claim that type hints were removed, please share where. It may be about a specific deprecation, such as older `typing` aliases being superseded. I can look into that.

## Sources

1. [Latest Update on Python 4.0 - GeeksforGeeks](https://www.geeksforgeeks.org/python/latest-update-on-python-4/)
2. [typing — Support for type hints (Python docs)](https://docs.python.org/3/library/typing.html)
3. [Python 4 Isn't Coming Out Anytime Soon - Built In](https://builtin.com/software-engineering-perspectives/python-4)
