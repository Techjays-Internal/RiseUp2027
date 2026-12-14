# Creating and activating a Python venv

## Summary
Create the environment once per project with `python -m venv <dir>`. Then activate it with the script in its `bin` (macOS/Linux) or `Scripts` (Windows) folder. `.venv` is the common directory name [1][2].

## 1. Create
From your project directory:
```
python -m venv .venv        # Windows
python3 -m venv .venv       # macOS/Linux, if `python` isn't available
```
- The `venv` module ships with Python, so there is nothing to install [1][2].
- On Ubuntu/Debian you may first need `sudo apt install python3-venv` [2][3].
- To use a specific Python version, run for example `python3.14 -m venv .venv` or `py -3.14 -m venv .venv` [2].
- pip is installed into the environment by default [1].

## 2. Activate
| Shell | Command |
|---|---|
| bash/zsh | `source .venv/bin/activate` |
| fish | `source .venv/bin/activate.fish` |
| csh/tcsh | `source .venv/bin/activate.csh` |
| Windows cmd.exe | `.venv\Scripts\activate.bat` |
| Windows PowerShell | `.venv\Scripts\Activate.ps1` |

These commands come from the official docs [1] and are consistent with [2][3]. Activation prepends the environment's `bin`/`Scripts` directory to `PATH`. Your prompt then shows `(.venv)` [1][2].

If PowerShell blocks the script, run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser` once [1][2].

## 3. Use and leave
- With the environment active, `pip install requests` installs only into that environment [3].
- Run `deactivate` to exit [2][3].
- Activation lasts only for the current terminal session, so re-activate in each new terminal [2].
- Activation is optional. You can call the environment's interpreter directly, for example `.venv/bin/python` [1].
- Don't commit the environment to Git, and don't move or copy it. Delete it and recreate it instead [1].

## Notes
The sources agree on the commands. GeeksforGeeks lists the PowerShell activation on macOS/Linux with Windows-style paths, which looks sloppy. The official docs use `<venv>/bin/Activate.ps1` for that case [1].

## Sources

1. [venv — Creation of virtual environments (Python docs)](https://docs.python.org/3/library/venv.html)
2. [Python venv: How To Create, Activate, Deactivate, And Delete (Python.land)](https://python.land/virtual-environments/virtualenv)
3. [How to Create a Python Virtual Environment (GeeksforGeeks)](https://www.geeksforgeeks.org/python/create-virtual-environment-using-venv-python/)
