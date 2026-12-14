# Setting a permanent environment variable on Windows

**Short answer:** Use the Environment Variables dialog (GUI), the `setx` command, or PowerShell's `[Environment]::SetEnvironmentVariable` with a User or Machine scope. These persist. The CMD `set` command and PowerShell's `$env:VAR = ...` only affect the current session [1][3].

## Option 1: GUI (safest, especially for PATH)
1. Open Settings, go to System, then About, then "Advanced system settings".
2. Click **Environment Variables…**.
3. Under *User variables* (your account only) or *System variables* (all users, needs admin), click **New…** or **Edit…**. Enter the name and value.
4. Click OK in every dialog. Restart open programs (CMD, PowerShell, IDEs), because running programs won't see the change [2].

## Option 2: `setx` (command line)
```
setx MY_VAR "value"          :: user scope
setx MY_VAR "value" /m       :: system scope (run as Administrator)
```
- `setx` writes to the registry. The new value appears only in *future* command windows, not the current one [1][2].
- Values over 1024 characters are truncated. Microsoft warns this can cause data loss for existing variables [1].
- `setx` expands `%VAR%` references to their current values [1]. So `setx PATH "%PATH%;C:\new"` is risky. It copies the merged user and system PATH into one scope and may truncate it [2]. Use the GUI to edit PATH.

## Option 3: PowerShell
```powershell
[Environment]::SetEnvironmentVariable('MY_VAR','value','User')
[Environment]::SetEnvironmentVariable('MY_VAR','value','Machine')  # needs admin
```
Microsoft's docs say that changing the Machine or User scopes requires the `System.Environment` methods. They also list the System Control Panel and your PowerShell profile as other persistent methods [3]. New windows need to be opened to see the change. If a reopened terminal still shows the old value, sign out and back in [4]. Don't overwrite PATH with a single folder. Append to it instead [4].

## Where it's stored
User variables are in `HKEY_CURRENT_USER\Environment`. System variables are in `HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment` [2].

Note: [2] and [4] are third-party sites. Their claims are consistent with Microsoft's documentation [1][3].

## Sources

1. [setx | Microsoft Learn](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/setx)
2. [How to Set Environment Variables in Windows (GUI, CMD, setx)](https://envmanager.com/blog/how-to-set-environment-variables-windows)
3. [about_Environment_Variables - PowerShell | Microsoft Learn](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_environment_variables?view=powershell-7.6)
4. [Get and Set Environment Variables in PowerShell](https://www.windows-commandline.com/powershell-environment-variables/)
