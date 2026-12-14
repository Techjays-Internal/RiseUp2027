# Creating and activating a Python venv

**Summary:** From your project folder, run `python -m venv .venv` to create the environment, then activate it with `source .venv/bin/activate` (macOS/Linux) or `.venv\Scripts\activate` (Windows). Activation must be repeated in each new terminal session.

**1. Create the environment**
- Run `python3 -m venv .venv` on macOS/Linux, or `py -m venv .venv` on Windows [2]. The official docs use `python -m venv /path/to/new/virtual/environment` [1].
- This creates the `.venv` directory with a `pyvenv.cfg` file and a `bin` (or `Scripts` on Windows) subdirectory [1].
- `.venv` is the conventional name, and tools such as VS Code and uv look for it automatically [3].
- To use a specific Python version, name it explicitly, e.g. `python3.14 -m venv .venv` or `py -3.14 -m venv .venv` on Windows [3].
- On Ubuntu/Debian, venv may be a separate package. If you see an error about `ensurepip`, install it with `sudo apt install python3-venv` [3].

**2. Activate it**

| Shell | Command |
|---|---|
| bash/zsh (macOS/Linux) | `source .venv/bin/activate` |
| fish | `source .venv/bin/activate.fish` |
| csh/tcsh | `source .venv/bin/activate.csh` |
| Windows cmd.exe | `.venv\Scripts\activate.bat` |
| Windows PowerShell | `.venv\Scripts\Activate.ps1` |

Activation prepends the environment's bin/Scripts directory to your PATH [1]. Your prompt usually shows `(.venv)` once it is active [3].

**3. Windows PowerShell execution policy**
If PowerShell blocks `Activate.ps1`, allow local scripts for your user account once: `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser` [1][3]. Running `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` is the same fix [3].

**4. Verify it is active**
Run `which python` (macOS/Linux) or `where python` (Windows). The output should point inside `.venv` [2]. Python itself can also confirm this: `python -c "import sys; print(sys.prefix)"` should print the venv path [3].

**5. Install packages and deactivate**
With the environment active, use `python -m pip install <package>` [2]. Run `deactivate` to leave the environment [2]. Closing the terminal also deactivates it, so you must reactivate it in a new session [2].

**Notes**
- Keep `.venv` out of version control (e.g., add it to `.gitignore`) [2]. Python 3.13+ venv creates a `.gitignore` for Git by default [1].
- To delete an environment, remove its directory (`rm -r .venv`, or `rmdir /s .venv` in cmd) [3].
- Sources differ slightly on whether to call the interpreter `python`, `python3`, or `py`. That depends on your OS and installation, so use whichever command works on your system.
- Sources reviewed: the official Python docs and the PyPA guide were consistent with each other. The python.land article is a third-party tutorial, and its details matched the official docs.

## Sources

1. [venv — Creation of virtual environments (Python docs)](https://docs.python.org/3/library/venv.html)
2. [Install packages in a virtual environment using pip and venv (PyPA)](https://packaging.python.org/en/latest/guides/installing-using-pip-and-virtual-environments/)
3. [Python venv: How To Create, Activate, Deactivate, And Delete (python.land)](https://python.land/virtual-environments/virtualenv)
