# Creating and activating a Python venv

## Summary
`venv` ships with Python. You create the environment once per project with `python -m venv <dir>`. You then activate it in each new terminal session with the activation script for your OS and shell [1][2][3][4].

## 1. Create
From your project directory run:
```
python -m venv .venv        # Windows
python3 -m venv .venv       # macOS/Linux (if `python` isn't available)
```
- This creates the directory and puts a copy or symlink of the interpreter, plus pip, inside it [1][3].
- `.venv` is a common name. It keeps the directory hidden in most shells and avoids clashing with `.env` files [1]. `venv` and `env` are also common names [4].
- The venv uses the Python version you ran the command with. To pick one explicitly, use `python3.14 -m venv .venv` or, on Windows, `py -3.14 -m venv .venv` [1][2].
- On Debian and Ubuntu you may first need `sudo apt install python3-venv` [2][4].

## 2. Activate
| Platform / shell | Command |
|---|---|
| macOS/Linux bash/zsh | `source .venv/bin/activate` |
| fish | `source .venv/bin/activate.fish` |
| csh/tcsh | `source .venv/bin/activate.csh` |
| Windows cmd.exe | `.venv\Scripts\activate.bat` |
| Windows PowerShell | `.venv\Scripts\Activate.ps1` |

These commands come from the Python docs [3], and the other sources give the same ones [2][4]. When the environment is active, the prompt shows `(.venv)`. Activation puts the environment's `bin` or `Scripts` directory at the front of `PATH`, so `python` and `pip` refer to the environment's copies [3].

If PowerShell blocks the script, run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser` [2][3].

## 3. Use and deactivate
- Install packages with `python -m pip install <package>` [1].
- Save the package list with `python -m pip freeze > requirements.txt` [1].
- Leave the environment with `deactivate` [1].
- Check that you're using the right Python with `which python` (Linux/macOS) or `Get-Command python` (PowerShell) [2].

## Notes
- Activation is optional. You can call the environment's interpreter by its full path, for example `.venv/bin/python script.py` [3].
- Activation lasts only for the current terminal session [2].
- Don't commit the venv to source control, and don't move or copy it. Recreate it instead [3].
- The sources agree on all of this. The Python docs are the primary source, and python.land and GeeksforGeeks are independent tutorials.

## Sources

1. [Python tutorial: Virtual Environments and Packages](https://docs.python.org/3/tutorial/venv.html)
2. [Python venv: How To Create, Activate, Deactivate, And Delete (python.land)](https://python.land/virtual-environments/virtualenv)
3. [venv — Creation of virtual environments (Python docs)](https://docs.python.org/3/library/venv.html)
4. [How to Create a Python Virtual Environment (GeeksforGeeks)](https://www.geeksforgeeks.org/python/create-virtual-environment-using-venv-python/)
