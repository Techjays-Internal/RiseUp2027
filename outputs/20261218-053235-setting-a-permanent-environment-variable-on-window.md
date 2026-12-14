# Setting a permanent environment variable on Windows

You can set a permanent environment variable in three ways: the graphical interface, `setx` in Command Prompt, or PowerShell. All three write the variable to the registry, so it persists across reboots.

## 1. Graphical interface
Go to Control Panel ➞ System ➞ Advanced ➞ Environment Variables. Add the variable under **User variables** or **System variables** [2]. Microsoft says system variables can be set manually through Control Panel or a registry editor [1]. I didn't fetch a page that walks through the GUI steps in detail. The path above comes from SS64's summary.

## 2. Command Prompt: `setx`
- For your user account only: `setx MYVAR "value"`. This writes to HKCU\Environment.
- For all users, from an elevated (admin) prompt: `setx MYVAR "value" /m`. This writes to HKLM [1][2].

Caveats:
- The change appears only in **new** command windows. It doesn't affect the current CMD or PowerShell session [1][2]. If you need the variable now, also run `set MYVAR=value`.
- `setx` truncates values longer than 1024 characters. This is a known trap when editing PATH [1][3]. Don't use `setx PATH "%PATH%;..."`. It can lose data, and it expands any variable references already in PATH [1]. For PATH, use the GUI instead.
- `set` on its own affects only the current console window [1].
- To delete a persistent variable, use the GUI or run `REG delete HKCU\Environment /V name`. A deletion made this way takes effect at the next logon [2].

## 3. PowerShell
- User scope: `[Environment]::SetEnvironmentVariable('MYVAR','value','User')`
- System scope: use `'Machine'` instead of `'User'`. This needs admin rights.
- To remove a variable, pass `$null` as the value [3].

Setting `$env:MYVAR = '...'` lasts only for that PowerShell session. As with `setx`, the current session won't see a variable set this way, so set `$env:` as well if you need it immediately [3].

## Notes
- If the same variable exists at both user and system level, the user value takes precedence [2].
- The sources agree with each other. Source [3] is a smaller site that cites Microsoft's documentation for the PowerShell method. I didn't open that Microsoft page myself.
- Microsoft's page [1] says "System variables are manually configurable through Control Panel or through a registry editor". It also calls `setx` "the only command-line or programmatic way" to set system values. That is slightly outdated, because the .NET method above also works.

## Sources

1. [setx | Microsoft Learn](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/setx)
2. [SETX - SS64](https://ss64.com/nt/setx.html)
3. [Set Environment Variables Permanently on Windows](https://cmdcv.com/en/set-environment-variable-windows)
