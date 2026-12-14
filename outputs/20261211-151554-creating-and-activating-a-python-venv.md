# Creating and activating a Python venv

## Summary
Create the environment once per project with `python -m venv .venv`, then activate it in each new terminal session. This is consistent across the official Python docs, the Python Packaging guide and python.land.

## 1. Create
From your project directory:
- macOS/Linux: `python3 -m venv .venv`
- Windows: `py -m venv .venv` (or `python -m venv .venv`)

The last argument is the directory to create. `.venv` is the common name: it stays hidden in listings and avoids clashing with `.env` files [1][2]. The environment uses the Python version that ran the command [1]. Add the directory to `.gitignore` [2].

Debian/Ubuntu note: if you get an `ensurepip` error, run `sudo apt install python3-venv` first [3].

## 2. Activate
- macOS/Linux (bash/zsh): `source .venv/bin/activate`
- Windows cmd: `.venv\Scripts\activate` (or `activate.bat`)
- Windows PowerShell: `.venv\Scripts\Activate.ps1`. If scripts are blocked, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` [3].
- csh/fish: use `activate.csh` or `activate.fish` [1].

Your prompt will then start with `(.venv)`. To confirm, run `which python` (Windows: `where python`). The path should point into `.venv` [2].

## 3. Use and deactivate
- While active, `python -m pip install <package>` installs into the environment only [1][2].
- Leave the environment with `deactivate`. Closing the shell also deactivates it. To reuse the environment later, activate it again rather than recreating it [2].

## Sources
Activation lasts only for the current terminal session [3]. The only disagreement is cosmetic: the docs use `tutorial-env` as the name, while the other two sources use `.venv`.

## Sources

1. [Python docs: Virtual Environments and Packages](https://docs.python.org/3/tutorial/venv.html)
2. [Python Packaging guide: Install packages using pip and venv](https://packaging.python.org/guides/installing-using-pip-and-virtualenv)
3. [Python venv: How To Create, Activate, Deactivate, And Delete (python.land)](https://python.land/virtual-environments/virtualenv)
