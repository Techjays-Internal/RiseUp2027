# Setup on a new machine

Everything needed to get this project running from zero (macOS; Linux is the same apart from `brew`).
Tested on macOS (Apple Silicon), 4 Dec 2026.

## 1. Tools

| Tool | Version used | Install |
|---|---|---|
| Homebrew | any | https://brew.sh |
| Node.js | **22+** (subAPI refuses older) | `brew install node@22` |
| uv (Python manager) | 0.13.7 | `brew install uv` |
| Python | 3.12 (uv downloads it) | automatic via `uv sync` |
| Claude Code CLI | 2.1.280 | https://claude.com/claude-code |
| git, gh | any | `brew install git gh` |

**Node 22 without replacing your default Node.** `brew install node@22` is "keg-only", so your existing
`node` stays as it was. Use it only for subAPI:

```sh
export PATH="/opt/homebrew/opt/node@22/bin:$PATH"   # in the terminal where you run subAPI
node --version                                      # v22.x
```

To make Node 22 your default, add that `export` line to `~/.zshrc`.

## 2. subAPI (the LLM gateway the bootcamp requires)

subAPI is a local OpenAI-compatible endpoint that runs requests through your **Claude Code login**.
No API key is issued and none is needed. Repo: https://github.com/arjun-techjays/subAPI
(**read and run only. Don't commit or push to it.**)

```sh
cd ~/Desktop/techjays                     # keep it next to this project
gh repo clone arjun-techjays/subAPI
cd subAPI
claude auth login                         # once per machine, if not logged in
cp .env.example .env
```

Edit `subAPI/.env`:

```sh
SUBAPI_DEFAULT_PROVIDER=claude            # we don't use Codex
SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true     # frameworks may send temperature etc.; otherwise 400
```

Then:

```sh
export PATH="/opt/homebrew/opt/node@22/bin:$PATH"
npm run doctor       # expect: "claude: 2.1.x ... Authentication: claude.ai" (codex errors are fine)
npm start            # leave this terminal open; gateway on http://127.0.0.1:8787
```

Check it from another terminal:

```sh
curl -s localhost:8787/health
curl -s http://127.0.0.1:8787/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"claude","messages":[{"role":"user","content":"Say hello in one sentence."}]}'
```

## 3. This project

Repo: https://github.com/Althaf-Moideen/rise-up-2027-poc (private; log in to the Techjays GitHub
account with `gh auth login --web`, then `gh auth setup-git`).

```sh
cd ~/Desktop/techjays
gh repo clone Althaf-Moideen/rise-up-2027-poc application
cd application
uv sync                                  # creates .venv with Python 3.12 + dependencies
uv run playwright install chromium       # headless browser used to render the PDF (~100 MB)
cp .env.example .env                     # defaults already point at subAPI
uv run offer-booklet "Offers near Kakkanad, Kochi"
uv run python -m evals.run
```

## 4. Moving to another machine

Copy or clone the project folder, then repeat sections 1–3. Don't copy `.venv/` (it's machine-specific;
`uv sync` rebuilds it). `output/` and `traces/` are generated and git-ignored. Copy `.env` by hand if you
changed it; it is never committed.

## subAPI limits that matter for this project

| Limit | Effect | What we do |
|---|---|---|
| Chat Completions only (no Responses API, no native Anthropic API) | Framework must support an OpenAI-compatible base URL | Pydantic AI `OpenAIChatModel` |
| Tool calling is emulated; argument schemas are **not validated** | The model can send bad arguments | Pydantic models validate tool args; the raw loop catches bad JSON/args |
| Assistant messages must have **text** content (`null` → 400 "Only text message content is supported") | Breaks the usual "append the SDK message" pattern | The raw loop builds the assistant message with `content: ""` |
| Rejects `temperature`, `max_tokens`, … unless `SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true` | Framework defaults can 400 | Set it to true in subAPI's `.env` |
| A new CLI process per request, 2 at a time | ~3–8 s per model call | Few steps; parsing is plain code; evals run 2 in parallel |
| No image input | Can't read product images | Offers come from HTML text |
| Counts against your Claude subscription window | Heavy eval runs use it up | Default model Sonnet at low effort; run single cases while iterating |

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Cannot reach the LLM endpoint at http://127.0.0.1:8787/v1` | subAPI isn't running: `npm start` in the subAPI folder |
| subAPI `npm start` fails on Node version | Use Node 22: `export PATH="/opt/homebrew/opt/node@22/bin:$PATH"` |
| `503 provider_authentication` | `claude auth login` as the same OS user that runs subAPI |
| `429 provider_rate_limit` | Subscription window used up; wait for the reset (`curl localhost:8787/health` shows when) |
| `400 ... unsupported parameter` | `SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true` in subAPI `.env`, restart subAPI |
| PDF step fails: `Executable doesn't exist` | `uv run playwright install chromium` |
