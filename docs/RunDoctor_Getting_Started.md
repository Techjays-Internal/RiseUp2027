# RunDoctor: getting started with Claude Code

These are step-by-step instructions to set up the project on your Mac and hand it to Claude Code. Do steps 1–6 once; step 7 is the daily routine.

## Files you need (from this chat)

- `CLAUDE.md` — the project brief. Claude Code reads it automatically.
- `RunDoctor_RiseUp_Proposal.pdf` — the proposal.

Download both before you start.

---

## Step 1: Check the tools on your Mac

Open Terminal and run:

```bash
python3 --version   # needs 3.11 or newer
node -v             # needs 22 or newer (for SubAPI)
brew --version      # Homebrew, to install Tesseract
claude --version    # Claude Code
```

Install anything that's missing:

- **Python 3.11+:** `brew install python@3.12`
- **Node 22+:** `brew install node`
- **Tesseract OCR:** `brew install tesseract`
- **Claude Code:** follow the install steps at https://docs.claude.com/en/docs/claude-code, then run `claude` once and sign in.

## Step 2: Create the project folder

```bash
mkdir -p ~/Projects/rundoctor/docs
cd ~/Projects/rundoctor
git init
```

## Step 3: Put the two files in place

- Move `CLAUDE.md` into `~/Projects/rundoctor/`.
- Move `RunDoctor_RiseUp_Proposal.pdf` into `~/Projects/rundoctor/docs/`.

Check with:

```bash
ls ~/Projects/rundoctor ~/Projects/rundoctor/docs
```

You should see `CLAUDE.md` and `docs` in the first list, and the PDF in the second.

## Step 4: Set up SubAPI (free LLM calls)

SubAPI is Arjun's local wrapper. It gives the agent an OpenAI-compatible endpoint that runs on your Claude Code and Codex subscriptions. Keep it in its own folder:

```bash
cd ~/Projects
git clone https://github.com/arjun-techjays/subAPI
cd subAPI
cp .env.example .env
```

Then follow its README to configure and start it. Leave it running in its own Terminal tab while you work. Its endpoint is `http://127.0.0.1:8787/v1`. Use the README's doctor or health check to confirm it's working, and note the model aliases it lists (one for Claude, one for Codex/GPT).

If anything in SubAPI doesn't work, ask Arjun. You can also continue with Week 1's generator, which needs no LLM.

## Step 5: Start Claude Code in the project folder

Open a new Terminal tab:

```bash
cd ~/Projects/rundoctor
claude
```

## Step 6: Send this first message

Copy and paste it as one message:

> Read CLAUDE.md and the proposal in docs/ carefully. This is my Rise Up project, RunDoctor. The weekly deliverables follow the RiseUp 2027 Engineering playbook, summarised in CLAUDE.md. We're in Week 1 and starting on Wednesday, so follow the compressed Week 1 plan. Submission is Friday 6 PM IST through bootcamp-submit.
>
> Today (Wednesday): set up the project (venv, requirements.txt, .env.example, README.md, DECISIONS.md, PROGRESS.md). Don't install anything system-wide without asking me. Write the README problem statement, the "why an agent and not one LLM call" paragraph, and 5 example inputs with expected behaviour. Then build the generator: about 15 synthetic RPA/OCR runs across the three failure types, each with a JSON step log, a Playwright screenshot per step and a hidden ground-truth label. No OCR confidence scores, synthetic names and data only.
>
> Show me how to run it and one example run so I can check it. Remember: no paid APIs. LLM calls go only through SubAPI via .env.

**Thursday morning:**

> Read CLAUDE.md and PROGRESS.md. Build the raw agent loop with no framework (1–2 tools, max-steps limit) using SubAPI from .env, and note what was tedious in DECISIONS.md. Then shortlist 3 frameworks, spike the top 2 briefly, and write the decision and trade-offs in DECISIONS.md.

**Thursday afternoon:**

> Rebuild the agent in LangGraph with the 3 tools and the two-stage flow (preliminary → screenshot → confirmed). Save a JSON trace for every run (model calls, tool calls, results, tokens, latency). Create 10–15 eval cases and a pass/fail eval runner, and update the README with how to run the agent and the evals. Then run the evals and show me the results.

**Friday (before 6 PM IST):**

> Fix the worst eval failures, add an architecture sketch to the README, check the project works from a fresh clone, and add the Week 1 reflection to DECISIONS.md. Then commit and walk me through running bootcamp-submit. Make sure SubAPI is running.

## Step 7: Daily routine (about an hour a day)

**Start of each session** (`cd ~/Projects/rundoctor && claude`):

> Read CLAUDE.md, PROGRESS.md and DECISIONS.md. Remind me where we are, then continue with today's tasks for this week from CLAUDE.md. Keep each step small and tell me how to check it.

**Before stopping:**

> Update PROGRESS.md and DECISIONS.md, then make a local git commit with a clear message.

**Thursday:**

> Draft this week's Rise Up write-up from what we actually built: the problem, what I built this week, how to demo it, results so far, and what's next. Also give me a 5-minute Saturday demo script.

**Friday:** paste the write-up into your template and the Rise Up form, run `bootcamp-submit` by 6 PM IST with SubAPI running, then do a full dry run of the demo and record a short backup video.

## bootcamp-submit

The playbook says the Friday submission freezes your code on a locked branch in the bootcamp repo and evaluates it on your own machine. When Arjun shares the tool and instructions, tell Claude Code:

> Here are the bootcamp-submit instructions: [paste]. Install it, run `bootcamp-submit check`, and fix anything red. Don't push manually.

Things to confirm with Arjun:
- How to install `bootcamp-submit` and where the bootcamp repo is.
- That SubAPI can be used for the evaluation runs; it has to be running on your Mac at that time.

## Quick checklist

- [ ] Tools installed (Python, Node, Tesseract, Claude Code)
- [ ] `~/Projects/rundoctor` created with `CLAUDE.md` and `docs/` holding the proposal
- [ ] SubAPI running at `http://127.0.0.1:8787/v1`
- [ ] `bootcamp-submit` installed and `bootcamp-submit check` green
- [ ] Week 1: README, DECISIONS.md, raw loop, framework choice, LangGraph agent, traces, 10–15 evals
- [ ] Submitted by Friday 6 PM IST; Saturday demo ready
