# Creating and activating a Python venv

## Summary
`venv` is in Python's standard library. You create the environment once with `python -m venv <dir>`. You activate it in each new terminal session with the activation script inside that directory. `.venv` is the conventional directory name [1][2][3].

## Steps
1. **Create it.** Run this from your project directory [1][2]:
   - macOS/Linux: `python3 -m venv .venv`
   - Windows: `py -m venv .venv` (or `python -m venv .venv`)
2. **Activate it** [1][2][3]:
   - macOS/Linux (bash/zsh): `source .venv/bin/activate`
   - Windows cmd: `.venv\Scripts\activate` (or `activate.bat`)
   - Windows PowerShell: `.venv\Scripts\Activate.ps1`
   - For csh or fish, use `activate.csh` or `activate.fish` instead [1].
3. **Check that it worked.** Your prompt gets a `(.venv)` prefix. `which python` (Linux/macOS) or `where python` (Windows) should point inside `.venv` [2][3].
4. **Install packages.** While the environment is active, run `python -m pip install <package>`. The packages go into that environment only [1][2].
5. **Deactivate it.** Run `deactivate`. Closing the shell also deactivates it. To reuse the environment later, activate it again. You don't need to recreate it [1][2].

## Notes
- The environment uses the Python version you created it with. For example, `python3.12 -m venv` gives you 3.12 [1].
- Exclude the environment directory from version control, for example with `.gitignore` [2].
- On Debian/Ubuntu you may need `sudo apt install python3-venv` if you get an ensurepip error [3].
- If PowerShell blocks the script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` [3].
- Activation is a convenience. It puts the environment's `python` and `pip` first on your PATH [2].

No conflicts were found between the sources.

## Sources

1. [Python docs: Virtual Environments and Packages](https://docs.python.org/3/tutorial/venv.html)
2. [Python Packaging User Guide: Install packages using pip and venv](https://packaging.python.org/guides/installing-using-pip-and-virtualenv)
3. [Python.land: Python venv](https://python.land/virtual-environments/virtualenv)
