# Did Python 4.0 remove type hints?

**Short answer: the premise is false.** Python 4.0 doesn't exist, so it couldn't have removed type hints. I found no evidence that any Python release has removed them.

- Python 4.0 hasn't been released and isn't planned. Guido van Rossum said the core team isn't "thrilled about the idea of Python 4". He said there probably never will be a 4.0 and that versions will "just keep numbering until 3.99" [1]. Built In reports the same view. The reason is the compatibility pain of the Python 2→3 transition [2].
- Guido's only stated scenario for a 4.0 is a break in C-extension binary or API compatibility, possibly alongside removing the GIL. It would not be a change to language features such as typing [1][2].
- Type hints are still supported and growing. The current Python docs (the page I read was for 3.15) describe the `typing` module as "Support for type hints". It keeps gaining features, such as the `type` alias statement added in 3.12. The runtime doesn't enforce hints. Third-party tools like type checkers use them [3]. Guido also said the team keeps strengthening optional static typing and sometimes borrows ideas from TypeScript [1].

**Caveat:** My sources are secondary reports of Guido's interview (GeeksforGeeks, Built In) and the official typing docs. I didn't find a primary transcript. I also didn't check every release's changelog. Nothing I read suggests type hints were removed or are about to be.

If you saw a claim that they were removed, tell me where. It may be a mix-up with something else, such as Python 2-era syntax or deprecated `typing` aliases. Those are deprecated individually, and the docs say removal isn't currently planned for some of them.

## Sources

1. [Latest Update on Python 4.0 - GeeksforGeeks](https://www.geeksforgeeks.org/python/latest-update-on-python-4/)
2. [Python 4 Isn’t Coming Out Anytime Soon - Built In](https://builtin.com/software-engineering-perspectives/python-4)
3. [typing — Support for type hints (Python docs)](https://docs.python.org/3/library/typing.html)
