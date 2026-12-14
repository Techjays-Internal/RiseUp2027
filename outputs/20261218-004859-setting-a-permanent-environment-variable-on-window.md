# Setting a permanent environment variable on Windows

**Short answer:** use the GUI (Environment Variables dialog) or the `setx` command. Both write to the registry, so the variable persists across reboots. Plain `set` only affects the current console window [1].

## Option 1: GUI
Open Control Panel → System → Advanced → Environment Variables [2]. Add the variable under *User variables* (current account) or *System variables* (all accounts; needs admin). Microsoft also says system variables can be configured through Control Panel or a registry editor [1]. In Windows 10/11 you can reach the same dialog by searching Start for "Edit the system environment variables" (this is from general knowledge, not from the sources I read).

## Option 2: Command line (`setx`)
- Current user: `setx MYVAR "C:\Data"` [3]
- All users (run Command Prompt as administrator): `setx MYVAR "C:\SharedData" /M` [1][3]

Caveats:
- The value is available only in **new** command windows, not the one where you ran `setx` [1][2][3].
- `setx` truncates values over 1024 characters. That can destroy an existing value, which is a real risk for PATH [1].
- `setx` expands variable references (for example `%JAVADIR%` inside PATH) into fixed values [1].
- A user variable overrides a system variable with the same name [2][3].

## Where they're stored
- User: `HKEY_CURRENT_USER\Environment`
- System: `HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Control\Session Manager\Environment` [2]

## Removing one
Use the GUI, or `REG delete HKCU\Environment /V variableName`. The deletion takes effect after the next logon [2].

## Notes
I could not read the Stack Overflow thread that came up in the search results, because the site blocked access. The three sources I did read agree with each other.

## Sources

1. [setx | Microsoft Learn](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/setx)
2. [SetX - SS64](https://ss64.com/nt/setx.html)
3. [Windows Environment Variables: List, Set and Use in CMD](https://www.windows-commandline.com/environment-variables/)
