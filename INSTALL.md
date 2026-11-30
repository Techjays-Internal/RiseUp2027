# Installing bootcamp-submit

`bootcamp-submit` submits your weekly bootcamp project. It freezes your code on GitHub, evaluates it on your computer with Claude Code, and records your score. Install it once, on day 1, then run it each Friday from your project folder.

**Before you start, you need:**

- A **Claude subscription** (Pro, Max, Team or Enterprise). The evaluation runs on your own subscription.
- A **GitHub account** that a facilitator has given **write access** to the bootcamp repo.
- **git**. On Windows, use [Git for Windows](https://git-scm.com/downloads/win), which also gives you Git Bash. On macOS, run `xcode-select --install` if `git --version` doesn't work.

## 1. Download

Open the bootcamp website and download the file for your computer from the **Download** section at the bottom of the page:

| Your computer | File |
| --- | --- |
| Mac (Apple Silicon or Intel) | `bootcamp-submit-<version>-macos.zip` |
| Windows | `bootcamp-submit-<version>-windows-x64.zip` |
| Linux (x86-64) | `bootcamp-submit-<version>-linux-x64.zip` |
| Linux (ARM64) | `bootcamp-submit-<version>-linux-arm64.zip` |

Unzip it. On a Mac, double-click it. On Windows, right-click → **Extract All**.

## 2. Install

### Mac and Linux

Open **Terminal**. On a Mac, press ⌘ Space, type `Terminal` and press Enter. Then run these two commands, adjusting the folder name to the version you downloaded:

```bash
cd ~/Downloads/bootcamp-submit-*-macos
```

```bash
bash install.sh
```

The script:
- copies `bootcamp-submit` into `~/.local/bin`
- on a Mac, removes the "downloaded from the internet" flag
- adds `~/.local/bin` to your PATH if it isn't there already
- runs `bootcamp-submit check`

### Windows

1. Open the unzipped folder and double-click **`install.cmd`**.
2. If Windows shows "Windows protected your PC", click **More info → Run anyway**. The program isn't code-signed, which is expected for this internal tool. If you see "Open File – Security Warning", click **Run**.
3. The script copies `bootcamp-submit.exe` into `%USERPROFILE%\.local\bin`, unblocks it, adds that folder to your PATH and runs `bootcamp-submit check`.

You can also run it from PowerShell inside the unzipped folder:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

## 3. Get every check green

`bootcamp-submit check` prints a checklist. Fix anything marked ✗, then run `bootcamp-submit check` again. Open a **new** terminal window first so the PATH change applies. Common items:

- **Claude Code isn't installed.** This is common if you've only used the Claude desktop app. `check` offers to install it with Anthropic's official installer; answer `y`.
- **Claude login.** `check` offers to sign you in. Answer `y`, your browser opens, and you sign in with the account that has your Claude subscription. You can also run `claude auth login` yourself. This is the only time a browser is involved; evaluations run quietly in the terminal.
- **Bootcamp repo access.** git must be able to push to the bootcamp repo with your GitHub account. The easiest way is to install the [GitHub CLI](https://cli.github.com) and run `gh auth login`, choosing HTTPS and "Authenticate Git with your GitHub credentials". GitHub Desktop or Git Credential Manager also work. If it says you have no write access, ask a facilitator to add your account.
- **Git Bash (Windows).** Install [Git for Windows](https://git-scm.com/downloads/win) and open a new terminal.

When everything is ✓, you're ready.

## 4. Submitting (each Friday)

1. Open a terminal **in your project folder**, the one with your agent's code. Or see "Prefer double-clicking?" below. It doesn't matter whether your code is committed, pushed to your own GitHub repo, or not in git at all.
2. Run:

   ```bash
   bootcamp-submit
   ```
3. Confirm your GitHub username and pick your stream.
4. Check the summary: your username, stream, week, project folder, and how many files will be submitted. Then answer `y` to submit, or `n` to cancel.
5. Keep the window open while it evaluates. That usually takes a few minutes, and the limit is set per week.
6. You'll see your score and, for each item, **why** you got it and **what to improve**.

### Prefer double-clicking?

After you've run the installer once, you can submit without typing commands:

1. Copy `bootcamp-submit` (`bootcamp-submit.exe` on Windows) from the unzipped download folder into your **project folder**.
2. Double-click it there. A terminal window opens and it submits **the folder it's in**. The first line says which folder it's using.
3. On Windows, the window stays open at the end until you press Enter.

The copied program file is never included in your submission.

What gets submitted:

- **Your files as they are now**, including changes you haven't committed. bootcamp-submit takes a snapshot itself; you don't need to commit or push anything.
- **Never your git history.** Only the current files are uploaded, so nothing from your own (possibly private) repo's past commits is shared.
- **Not included:** `.env` files, `node_modules`, virtualenvs (`.venv`, `venv`), Python caches, and anything listed in your `.gitignore`. Your `.env` files stay on your machine, but your agent can still read them while it's being evaluated.
- Files over 95 MB, or projects over 300 MB, are refused. Add data and model files to `.gitignore`.

**Submitting is final.** Your snapshot is frozen on a branch that can't be changed, and you get one submission per week. If something went wrong, ask a facilitator for a reset.

Other commands:

| Command | What it does |
| --- | --- |
| `bootcamp-submit status` | Shows whether you've submitted this week and, once it's evaluated, your score and feedback again |
| `bootcamp-submit rescore` | Re-runs the evaluation if a submit was interrupted (crash, network, Ctrl-C). Run it on the same computer. |
| `bootcamp-submit check` | Re-checks this computer |
| `bootcamp-submit --version` | Shows the installed version |

## Troubleshooting

- **`command not found: bootcamp-submit`** (or "not recognized" on Windows): open a new terminal window. If it still fails, run it by its full path: `~/.local/bin/bootcamp-submit` on Mac/Linux, `%USERPROFILE%\.local\bin\bootcamp-submit.exe` on Windows.
- **Mac: "bootcamp-submit can't be opened because Apple cannot check it for malicious software".** The install script normally prevents this. If you copied the file by hand, run:

  ```bash
  xattr -d com.apple.quarantine ~/.local/bin/bootcamp-submit
  ```
- **"This version is older than the minimum"**: download the latest zip from the Drive link and run the installer again.
- **The evaluation failed or was interrupted**: your code is already submitted. Run `bootcamp-submit rescore`.
- **Anything else**: run the command again with `--debug` and send the output to a facilitator. It never shows the evaluation instructions.
