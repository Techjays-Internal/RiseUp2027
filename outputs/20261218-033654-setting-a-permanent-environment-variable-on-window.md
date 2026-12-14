# Setting a permanent environment variable on Windows (unverified)

**Insufficient evidence:** I could not read any web pages. Every page fetch failed with a network error, and the fetch tool was then switched off. The steps below come from general knowledge and are not checked against a source I read. Please confirm them against Microsoft's `setx` documentation.

Search results only suggested that these pages cover the topic. I did not read them, so I am not citing them: Microsoft Learn (`setx`), ss64 (`setx`), How-To Geek, Computer Hope, Windows Report and Geekrewind.

## Option 1: Graphical interface
1. Press Start and search for "Edit the system environment variables".
2. Click **Environment Variables…**.
3. Under **User variables** (current user only) or **System variables** (all users, needs admin), click **New…**.
4. Enter the name and value, then click OK.
5. Restart any open terminals or apps so they pick up the change.

## Option 2: `setx` in Command Prompt
- For the current user: `setx MY_VAR "my value"`
- For all users, from an elevated prompt: `setx MY_VAR "my value" /M`

`setx` only affects new processes, not the console you typed it in. Avoid `setx PATH ...`. It can truncate long values and overwrite your existing PATH. Edit PATH in the graphical interface instead.

## Option 3: PowerShell
- `[Environment]::SetEnvironmentVariable("MY_VAR","my value","User")`
- Use `"Machine"` instead of `"User"` for a system-wide variable, from an elevated prompt.

## Sources

_No reliable sources were found._
