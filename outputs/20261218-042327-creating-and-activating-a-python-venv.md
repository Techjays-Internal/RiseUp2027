# Creating and activating a Python venv

## Summary
`venv` is in the standard library. You create the environment once per project, then activate it in each new terminal session.

## Steps
1. **Create it.** Run this from your project directory [1][2]:
   - macOS/Linux: `python3 -m venv .venv`
   - Windows: `py -m venv .venv` (or `python -m venv .venv`)

   `.venv` is the conventional folder name. The Python version used to run the command is the version the environment gets [1]. To choose a version, use for example `python3.14 -m venv .venv` or `py -3.14 -m venv .venv` [3].

2. **Activate it.**
   - macOS/Linux (bash/zsh): `source .venv/bin/activate` [1][2]
   - Windows cmd: `.venv\Scripts\activate.bat` [3]
   - Windows PowerShell: `.venv\Scripts\Activate.ps1` [3]. If PowerShell says scripts are disabled, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once [3].
   - For csh or fish, use `activate.csh` or `activate.fish` instead [1].

   Your prompt will then show `(.venv)`. Activation puts the environment's `python` and `pip` first on your PATH [2]. You can check with `which python` (or `where python` on Windows) [2].

3. **Install packages.** With the environment active, run `python -m pip install requests` [1][2].

4. **Deactivate it.** Run `deactivate`. Closing the shell also deactivates it. To reuse the environment later, activate it again. You don't need to recreate it [2].

## Tips
- Add `.venv` to `.gitignore`. Don't commit it [2].
- Save your dependencies with `python -m pip freeze > requirements.txt`. Restore them with `python -m pip install -r requirements.txt` [1].
- On Debian/Ubuntu you may first need `sudo apt install python3-venv` [3].
- Many recent Linux distributions and Homebrew Python refuse a plain `pip install` outside a venv, with an "externally-managed-environment" error. A venv fixes that [3].

## Sources
Sources [1] and [2] are official Python documentation. [3] is a third-party tutorial. I found no conflicts between them.

## Sources

1. [12. Virtual Environments and Packages (Python docs)](https://docs.python.org/3/tutorial/venv.html)
2. [Install packages in a virtual environment using pip and venv (Python Packaging User Guide)](https://packaging.python.org/en/latest/guides/installing-using-pip-and-virtual-environments/)
3. [Python venv: How To Create, Activate, Deactivate, And Delete (Python.land)](https://python.land/virtual-environments/virtualenv)
