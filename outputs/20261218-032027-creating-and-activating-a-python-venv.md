# Creating and activating a Python venv

**Caveat:** I couldn't open any pages. Every fetch failed with a network error. The steps below come from my own knowledge, not from sources I read in this session, so none of them carry citations. The search results did point to the official Python docs (docs.python.org/3/library/venv.html and docs.python.org/3/tutorial/venv.html). Check the commands there.

## Steps

1. **Create** the environment. Run this in your project folder:
   - macOS/Linux: `python3 -m venv .venv`
   - Windows: `py -m venv .venv`

   `.venv` is the folder name. It is a common convention, but you can pick any name.

2. **Activate** it:
   - macOS/Linux (bash/zsh): `source .venv/bin/activate`
   - Windows PowerShell: `.venv\Scripts\Activate.ps1`
   - Windows cmd.exe: `.venv\Scripts\activate.bat`
   - fish: `source .venv/bin/activate.fish`

   Your prompt should then show `(.venv)`.

   If PowerShell blocks the script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

3. **Check** that it works. `which python` (macOS/Linux) or `where python` (Windows) should point inside `.venv`.

4. **Install packages.** `python -m pip install <package>` installs into the environment only.

5. **Deactivate** with `deactivate`. To delete the environment, remove the `.venv` folder.

## Tips
- Don't commit `.venv` to git. Add it to `.gitignore`.
- Save your dependencies with `pip freeze > requirements.txt`. Restore them with `pip install -r requirements.txt`.
- On some Debian/Ubuntu systems you may first need `sudo apt install python3-venv`.

## Sources

_No reliable sources were found._
