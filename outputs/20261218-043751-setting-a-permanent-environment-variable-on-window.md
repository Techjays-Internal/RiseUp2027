# Setting a permanent environment variable on Windows

## Summary
There are two main ways to make an environment variable permanent: the graphical Environment Variables dialog, or the `setx` command. A plain `set` only lasts for the current console window [1][3].

## Option 1: GUI
Go to Control Panel → System → Advanced → Environment Variables [2]. Add the variable under "User variables" for your account only, or under "System variables" for all users. Newly started programs see the change. Programs that are already open do not.

## Option 2: Command line with `setx`
- Current user: `setx VariableName "Value"` [1][3]
- All users: run the prompt as administrator and add `/M`: `setx VariableName "Value" /M` [1][3]

Things to know:
- `setx` writes to the registry. User variables go in `HKCU\Environment`. System variables go in `HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment` [2].
- The change appears only in **new** command windows, not in the window where you ran `setx` [1][2][3]. To use the value in the current session too, also run `set "VariableName=Value"` [3].
- If a user variable and a system variable have the same name, the user variable takes precedence [2].
- `setx` truncates values longer than 1024 characters. It also expands `%VAR%` references when it saves them. Be careful when using it on `PATH`, because it can cut off or overwrite the existing value [1].
- To delete a persistent variable, use the GUI or `REG delete HKCU\Environment /V variableName`. The deletion takes effect after the next logon [2]. Setting an empty value with `setx` only appears to delete the variable [2].

## Not verified
I did not fetch a page covering PowerShell's `[Environment]::SetEnvironmentVariable("Name","Value","User")`. It is a commonly used equivalent, but I can't cite a source for it here.

## Sources

1. [setx | Microsoft Learn](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/setx)
2. [SETX.exe - SS64](https://ss64.com/nt/setx.html)
3. [Windows Environment Variables: List, Set and Use in CMD](https://www.windows-commandline.com/environment-variables/)
