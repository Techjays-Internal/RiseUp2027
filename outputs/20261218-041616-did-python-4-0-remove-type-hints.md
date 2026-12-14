# Did Python 4.0 remove type hints?

**Short answer: it didn't. The question's premise is false.** Python 4.0 has not been released, and I found no evidence that type hints were removed from Python.

- Guido van Rossum has said Python 4.0 is not planned. He said there "probably never will be a version 4.0 and we'll just keep numbering until 3.99", because the Python 2→3 migration was so painful [1][2].
- He said a 4.0 might only happen if C-extension binary/API compatibility had to break, or if the GIL were removed [1][2]. Type hints are not mentioned as a reason.
- Type hints are still being developed. They were introduced in Python 3.5 and extended in later 3.x releases. Additions include `X | Y` unions, `ParamSpec`, `Self`, `TypeVarTuple` and others [3]. Van Rossum also said the core team still adds typing features, sometimes following TypeScript [1].

Caveat: some blog posts online describe "Python 4.0 breaking changes". I didn't rely on them. The sources I read show no such release. If you saw this claim somewhere specific, it is likely inaccurate or speculative. Also, Python type hints have never been enforced at runtime. They are optional and checked by external tools.

## Sources

1. [Latest Update on Python 4.0 - GeeksforGeeks](https://www.geeksforgeeks.org/python/latest-update-on-python-4/)
2. [Python 4 Isn't Coming Out Anytime Soon - Built In](https://builtin.com/software-engineering-perspectives/python-4)
3. [Summary of Major Changes Between Python Versions](https://www.nicholashairs.com/posts/major-changes-between-python-versions/)
