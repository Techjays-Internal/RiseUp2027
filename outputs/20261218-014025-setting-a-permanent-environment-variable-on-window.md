# Setting a permanent environment variable on Windows

There are three ways to set a permanent environment variable on Windows: the System Properties dialog, the `setx` command, and PowerShell's `[Environment]::SetEnvironmentVariable`. All three write the value to the User or Machine scope, which is stored in the registry. Choose User for your own account, or Machine (needs admin rights) for all users.

## 1. Graphical interface (safest, especially for PATH)
1. Open Settings, then System, then About, then "Advanced system settings". This opens System Properties. [2]
2. Click "Environment Variables...". [2]
3. Choose **User variables** (your account only) or **System variables** (all users, needs admin rights). [2]
4. Click New (or Edit), enter the name and value, and click OK on every dialog. [2]
5. Restart any programs that were already open, such as terminals and IDEs. They won't see the change until you do. [2]

## 2. Command Prompt: `setx`
```
setx MY_VAR "my value"        :: user scope
setx MY_VAR "my value" /m     :: system scope (run as Administrator)
```
- `setx` writes to the registry. [1] The variable is available only in **new** command windows, not the one where you ran `setx`. [1]
- `set MY_VAR=value` is temporary and lasts only for the current console window. [1]
- Values longer than 1024 characters are truncated. [1]
- Don't use `setx PATH "%PATH%;..."`. It expands variable references and can truncate PATH. [1] It can also copy the merged user and system PATH into your user PATH. [2] Use the GUI to edit PATH instead. [2]
- `setx` cannot remove values that were previously added to the local or system environments. [1]

## 3. PowerShell
Assigning `$env:NAME = ...` changes only the current session. To change the Machine or User scope you must use the `System.Environment` methods. [3] Microsoft lists three persistent options: edit your profile, call `SetEnvironmentVariable()`, or use the System Control Panel. [3]
```powershell
[Environment]::SetEnvironmentVariable('MY_VAR','my value','User')      # or 'Machine' (needs elevation)
```
Newly launched applications must inherit a refreshed environment. If reopening a terminal still shows the old value, signing out and back in is the reliable fallback. [4] Don't overwrite the whole PATH with a single folder. [4]

## Caveats
- The Microsoft PowerShell page was truncated, so I did not read its full text on the profile method.
- Guides [2] and [4] are third-party sites. Their advice matches Microsoft's documentation on the points I checked.
- I could not open the Stack Overflow answer on persistent variables. The site returned an HTTP 403 error.

## Sources

1. [setx | Microsoft Learn](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/setx)
2. [How to Set Environment Variables in Windows (GUI, CMD, setx)](https://envmanager.com/blog/how-to-set-environment-variables-windows)
3. [about_Environment_Variables - PowerShell | Microsoft Learn](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_environment_variables?view=powershell-7.6)
4. [Get and Set Environment Variables in PowerShell](https://www.windows-commandline.com/powershell-environment-variables/)
