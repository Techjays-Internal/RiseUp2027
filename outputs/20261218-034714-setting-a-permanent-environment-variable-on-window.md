# Setting a permanent environment variable on Windows

**Short answer:** Use `setx` in Command Prompt, or use the System Properties GUI. Either writes the variable to the registry, so it persists across windows and restarts.

**Method 1: Command line (`setx`)**
- User variable (current user only): `setx MYVAR "some value"` [1][2]
- System variable (all users, needs an elevated/Administrator prompt): add `/m`, e.g. `setx MYVAR "some value" /m` [1][3]
- `setx` writes to the registry: user variables go to `HKEY_CURRENT_USER\Environment`, system variables to `HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Control\Session Manager\Environment` [2][3].

**Method 2: GUI**
- Open Control Panel → System → Advanced system settings, then click **Environment Variables** [4][2]. From there you can add or edit user variables (top list) or system variables (bottom list, needs admin rights) [2]. The exact dialog button labels come from general knowledge; the cited sources confirm the menu path but not the dialog wording.

**Important caveats**
- `setx` does not change the current window. Variables set this way are only visible in newly opened Command Prompt/PowerShell windows [1][2]. Restart any terminal, IDE, or app that needs the new value; apps that were already running will not see it.
- Do not use plain `set` for this. `set` only affects the current console window and is lost when it closes [3].
- `setx` has a 1024-character limit on values, so it can truncate long values. A value containing `%PATH%` is expanded at the time you set it [1].
- CMD may fail to read variables longer than 8,191 characters [2].
- To remove a permanent variable, use the GUI, or `reg delete HKCU\Environment /v NAME /f` for user variables. `setx` cannot delete variables [1][2][3].

**Sources and conflicts:** The sources agree. The search tool was unavailable for part of this session, so I read four pages and did not check independent GUI tutorials.

## Sources

1. [setx | Microsoft Learn](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/setx)
2. [SETX - Set environment variables command (SS64)](https://ss64.com/nt/setx.html)
3. [How to Use Windows CMD Environment Variables (How-To Geek)](https://www.howtogeek.com/789660/how-to-use-windows-cmd-environment-variables/)
4. [Environment Variables | Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/procthread/environment-variables)
