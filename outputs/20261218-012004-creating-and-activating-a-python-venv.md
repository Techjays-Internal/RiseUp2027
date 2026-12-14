# Creating and activating a Python venv

## Summary
`venv` is built into Python. You create the environment once per project, then activate it in each new terminal session [1][2].

## 1. Create
From your project folder, run:
```
python -m venv .venv        # Windows (or python3 on macOS/Linux)
python3 -m venv .venv
```
- This creates the `.venv` directory with a copy of the interpreter and supporting files [1].
- `.venv` is the common name. The name hides the directory in most shells, and it avoids clashing with `.env` files [1][2]. Any name works. W3Schools uses `myfirstproject` [3].
- The venv uses the Python version you ran the command with. For example, `python3.12 -m venv` gives you 3.12 [1].
- On Ubuntu/Debian you may first need `sudo apt install python3-venv` [2].

## 2. Activate
| Shell | Command |
|---|---|
| Linux/macOS (bash/zsh) | `source .venv/bin/activate` |
| Windows cmd | `.venv\Scripts\activate.bat` |
| Windows PowerShell | `.venv\Scripts\Activate.ps1` |
| csh / fish | `activate.csh` / `activate.fish` in the same `bin` folder |

Sources: [1][2].

- Your prompt will then start with `(.venv)`. Running `python` now uses the environment's interpreter [1][2].
- If PowerShell says scripts are disabled, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` and try again [2].
- Activation lasts only for the current terminal session [2].

## 3. Use and leave
- Install packages with `python -m pip install <package>`. They go only into the venv [1][3].
- To check which Python is active, run `which python` on Linux/macOS or `Get-Command python` in PowerShell [2].
- Run `deactivate` to exit [1][3].
- To delete the environment, delete its folder [2][3].

## Notes
- The three sources agree on the commands. I found no conflicts.
- The Python docs tutorial uses `tutorial-env\Scripts\activate` on Windows. Python.land spells out the `.bat` and `.ps1` variants for cmd and PowerShell.

## Sources

1. [12. Virtual Environments and Packages (Python docs)](https://docs.python.org/3/tutorial/venv.html)
2. [Python venv: How To Create, Activate, Deactivate, And Delete (Python.land)](https://python.land/virtual-environments/virtualenv)
3. [Python Virtual Environment - venv (W3Schools)](https://www.w3schools.com/python/python_virtualenv.asp)
