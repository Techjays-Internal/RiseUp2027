# Did Python 4.0 remove type hints?

**Short answer: it didn't. The premise is false.** I found no evidence that a Python 4.0 exists, or that any Python version removed type hints.

- Python 4.0 has not been released. Guido van Rossum has said the core team isn't planning one. In his words: "probably there never will be a version 4.0 and we'll just keep numbering until 3.99" [1]. The team prefers yearly 3.x releases to avoid another disruption like the Python 2 to 3 transition [1][2].
- Van Rossum named only one realistic trigger for a 4.0. That is a forced break in C-extension binary or API compatibility, for example from removing the GIL [1][2]. Neither source mentions removing type hints.
- Type hints are still being developed. The same interview says the team keeps strengthening optional static typing and sometimes borrows ideas from TypeScript [1]. The `typing_extensions` project also keeps backporting new type-system features, such as `typing.TypeIs` from Python 3.13, and lets people try out new typing PEPs [3].

**Caveat:** Some web pages describe a "Python 4.0 preview" with breaking changes. I saw one in search results and did not open it. Treat such pages as unreliable unless they cite the official Python project. I could not read the TechRepublic article on Van Rossum's comments because the site blocked access. The Built In piece [2] quotes the same remarks. Sources [1] and [2] are secondary write-ups of Van Rossum's interview remarks, not the interview itself.

If you read a claim about type hints being removed somewhere specific, tell me where and I can check it.

## Sources

1. [Latest Update on Python 4.0 - GeeksforGeeks](https://www.geeksforgeeks.org/python/latest-update-on-python-4/)
2. [Python 4 Isn't Coming Out Anytime Soon - Built In](https://builtin.com/software-engineering-perspectives/python-4)
3. [python/typing_extensions (GitHub)](https://github.com/python/typing_extensions)
