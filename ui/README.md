# AgentAudit UI

A local web app for AgentAudit. It reads the CLI's output folders and starts the CLI for you. It does **not** replace the CLI: every job runs `src/cli.ts` exactly as you would from a terminal.

```powershell
cd ui
npm install
npm run build
npm start            # http://127.0.0.1:3100  (or: npm run dev)
```

Start SubAPI first, and keep the repo's `.env` in the folder above `ui/`, as the CLI needs.

| Page | What it shows |
|---|---|
| Overview | Case counts, the latest eval (dev vs held-out), recent runs |
| Run a job | Scan (a golden case or any folder), eval (all / dev / held-out / picked cases; engine aisdk, raw or single; model; max steps), attack (set, defences, one pair, repeats), judge (calibrate or judge a run), unit tests |
| Jobs → a job | The live output, streamed as it runs. Stop button; "Open result" when it finishes |
| Eval runs → a run | Pass/fail, recall, false positives, dev vs held-out, cost, harness counts; LLM judge grades if judged. Buttons to judge or resume |
| A case | What the case expects (issues and safe-code traps) next to the findings, tagged matched, extra or trap, and the step-by-step trace |
| Compare | Pick runs: baseline vs agent, model swap, repeats; dev vs held-out; per-case matrix with flipped cases highlighted; save as COMPARISON.md |
| Scans, Attacks | Saved scan reports with trace; attack matrices per defence and every attack's tool calls |
| Golden cases | All 51 cases, filter dev / held-out, scan any one with a click |

## Safety

- Binds to **127.0.0.1** only, so other machines can't reach it.
- Every POST must come from the same origin, so another website open in your browser can't start a job.
- Job requests are validated with zod (case ids, model names, attack names, eval folder names) and passed to `spawn` as an argument array with **no shell**.
- One job at a time, because SubAPI allows 2 concurrent requests.
- Folder names from URLs are checked before any file is read, which stops `../` tricks.
- The scan form accepts any folder on this machine, because that is what the CLI does. Only scan code you are allowed to send to your model provider.

Job output is also saved to `runs/ui-jobs/<id>.log`, which is git-ignored with the rest of `runs/`. The job list itself is in memory, so it clears when the server restarts; the results do not.
