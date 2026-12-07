# Bad News Delivery & Trade-Off Simulator (Week 2)

Open `bad-news-simulator.html` in any browser. It is one file, with no server, no API key, no
network calls and no saved data. Real project details stay on your machine.

## What it does

1. **Prepare the options.** Enter a blocker, the slip in working days, the remaining work, team size,
   people you could add, and any deferrable scope. It builds three options:
   - **A. Cut scope**: how much work to defer to hold the date.
   - **B. Add capacity**: how much time extra people recover, including ramp-up, and the cost.
   - **C. Shift the date**: the earliest safe date with full scope.
   It recommends one option (or B and A together), a decision deadline, and a briefing you can paste.
2. **Rehearse the call.** Pick a client persona. It pushes back over three turns. For each reply it
   checks six things (a number, a way forward, a decision with a deadline, no unkeepable promise,
   one apology at most, short enough to say) and shows a model answer.

## Limits

- The numbers come from a simple model: work divided by people, with a ramp-up penalty. It is a
  conversation aid, not a forecast. Check the inputs with the team before the call.
- The rehearsal checks wording with keyword rules. It cannot judge tone or whether the client
  believes you. Use it to build habits, then practise out loud.

## Five-minute talk track for Saturday

1. **The problem (30 s).** "When the client says everything is priority, I either say yes to everything or
   I defend the plan. Neither works."
2. **Demo the prep (90 s).** Load the sample, show the slip, then show that the three options turn
   "we're late" into "here is the trade-off and the decision I need".
3. **Demo the rehearsal (90 s).** Start the "everything is priority" persona. Reply once badly
   (vague, no ranking) and show the checks. Then reply with a ranking and a deadline.
4. **What it does not do (30 s).** The model is rough. The human still owns the conversation.
5. **Ask (30 s).** "Which real case should we run through next, and what numbers would you add?"

Before the presentation, pick one real delay, write its numbers on paper, and run it through the tool
on your own laptop only. Do not commit real project data to this repository.

## Live mode (optional, uses your Claude subscription through subAPI)

In the Rehearse tab, choose **Live Claude (subAPI)**, or use **Generate options with Claude** in Tab 1.
Scripted mode still works without any of this.

Setup, in Ubuntu (WSL) on the same PC as the gateway:

1. Start the gateway in its own window: `cd ~/subapi && npm start`. Leave it open.
2. Copy the two files from Windows into `~/simulator`:
   ```bash
   mkdir -p ~/simulator
   cp /mnt/c/Users/srten/Downloads/bad-news-simulator.html ~/simulator/
   cp /mnt/c/Users/srten/Downloads/serve.mjs ~/simulator/
   ```
   (Use the Desktop or wherever you saved them.)
3. Start the simulator server in a second window: `cd ~/simulator && node serve.mjs`
4. Open `http://localhost:8081/bad-news-simulator.html` in your Windows browser.

`serve.mjs` serves the page and forwards the gateway calls, so the browser never has to
call the gateway directly. The `SUBAPI_CORS_ORIGINS` line in `.env` is no longer needed.
Each live reply uses a little of your allowance. Replies go only to the local gateway.
