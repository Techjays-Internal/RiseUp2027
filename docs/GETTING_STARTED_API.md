# Getting started with the API key

Follow these steps once you've received a key from the team. Don't paste the key into chat, email, or any file in this project.

## 1. Store the key on your machine

Create a private file outside the project, so the key is never committed:

```bash
mkdir -p ~/.config/gapfinder
nano ~/.config/gapfinder/env        # or any editor
```

Put exactly one line in it, with your own key:

```bash
export ANTHROPIC_API_KEY="paste-the-key-here"
```

Lock the file down so only you can read it:

```bash
chmod 600 ~/.config/gapfinder/env
```

## 2. Load it in each terminal

```bash
source ~/.config/gapfinder/env
```

To load it automatically in every new terminal, add that same `source` line to `~/.zshrc` (macOS default) or `~/.bashrc` (Linux or Git Bash).

## 3. Check the connection

From the project folder:

```bash
cd handoff-gap-finder
python3 -m gapfinder.check
```

Expected output: `OK: the key works and the model responded.`

If it fails, the message tells you the likely cause:

| Message | Meaning | Action |
|---|---|---|
| `returned 401` | Key rejected | Re-copy the key from the team. Check for spaces or a line break. |
| `returned 403` | Key lacks permission | Ask the team to enable API access on it. |
| `returned 404` | Model not available to this key | Ask the team for the model name, then run `export GAPFINDER_MODEL="that-name"`. |
| `returned 429` | Rate or spend limit hit | Wait a minute and retry, or ask the team to raise the limit. |
| `could not reach the API` | Network or proxy | Check your VPN or company proxy settings. |

## 4. Run the first real comparison

Use the sample deals only. Harbor Health is the most useful demo.

```bash
python3 -m gapfinder samples/harbor_health --engine claude --out output/harbor_health_claude
python3 -m gapfinder.evaluate samples/harbor_health eval/labels_harbor_health.json --engine claude
```

Then compare with the offline baseline, which needs no key:

```bash
eval/run_all.sh --engine claude
```

## 5. Keep it safe

- Use sample or anonymised data only, unless your team's policy explicitly allows more.
- Don't commit the key. The project's `.gitignore` excludes `.env` files, but keep the key in `~/.config/gapfinder/env`, outside the project.
- Ask the team about spend limits and who to contact if the key is compromised. If you think it has leaked, ask them to revoke it and issue a new one.
- Usage is billed to the team account, so keep runs small while you're learning.

## 6. Questions to ask the team

- Which model should I use? Set `GAPFINDER_MODEL` to match.
- What is the monthly budget or per-run limit?
- Is it OK to use this key for sample deals in a bootcamp project?
- Who revokes or rotates the key if needed?

---

## Option B: run through subAPI (the team's suggested route)

The engineering manager suggested the subAPI gateway, at https://github.com/arjun-techjays/subAPI. Read this before setting it up.

**What it is:** a local server on your machine. It forwards each request to the Claude Code or Codex CLI that you're already signed in to, and that uses your subscription allowance. There is no API key. It is not a simulator; the answers come from the real model.

**What to expect:**
- **Results may differ from the API, and we don't know by how much yet.** The README says the gateway puts the conversation into a prompt and is a development adapter. subAPI also runs Claude at low thinking effort by default, which may affect the judgement step. Measure the gap before presenting any numbers. Until then, label every score "via subAPI" (see the comparison steps in the project README).
- **Slower.** Each request starts a CLI process. Two requests run at once by default, and each can take up to two minutes.
- **Subscription limits.** When your allowance window runs out, requests return 429 until it resets. Check the gateway's `GET /health` endpoint for the reset time.
- **Your account.** It uses the account you're logged in with, so your personal subscription if that's what you use. Ask the engineering manager to confirm that using it for this bootcamp project is allowed.

**Setup (macOS or Linux):**

1. Install Node 22 or newer, and the Claude Code CLI. Then sign in:
   ```bash
   claude auth login
   ```
2. Clone and check the gateway:
   ```bash
   git clone https://github.com/arjun-techjays/subAPI.git
   cd subAPI
   cp .env.example .env
   npm run doctor
   ```
   `doctor` checks the CLI setup and makes no model request.
3. Start the gateway in one terminal and leave it running:
   ```bash
   npm start
   ```
4. In a second terminal, point the project at it:
   ```bash
   export GAPFINDER_BASE_URL="http://127.0.0.1:8787/v1"
   export GAPFINDER_API_KEY="local-dev"
   export GAPFINDER_MODEL="claude"
   cd handoff-gap-finder
   python3 -m gapfinder.check
   ```
5. If the check passes, run the Harbor Health sample:
   ```bash
   python3 -m gapfinder samples/harbor_health --engine claude --out output/harbor_health_subapi
   python3 -m gapfinder.evaluate samples/harbor_health eval/labels_harbor_health.json --engine claude
   ```

Keep `GAPFINDER_BASE_URL` and the other variables in the same file as your key, `~/.config/gapfinder/env`, and load it the same way.

**If Gemini access comes through later:** the same client can use Google's OpenAI-compatible endpoint. Set `GAPFINDER_BASE_URL` to Google's base URL and `GAPFINDER_API_KEY` to the Gemini key, then set `GAPFINDER_MODEL` to a current Gemini model name. Check the exact base URL and model name in Google's current documentation before you use them.
