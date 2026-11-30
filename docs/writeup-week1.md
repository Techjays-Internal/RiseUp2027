# Week 1 write-up: Bug Hunter

## Intro
Bug Hunter is an AI tester for web apps. It opens a running app in a browser and uses it the way real users would. Each hunt plays one kind of user, called a persona: a first-time admin, an impatient person on a phone, someone in another language and time zone, someone who types unexpected input, or someone who uses only the keyboard. Different users run into different bugs. When it thinks something is broken, it must prove it: it writes an automated test that shows the problem. A finding with no working test is thrown away.

This week's goal was the first half of that idea: explore an app, report bugs, and prove each one. To measure it, I built a small to-do app and planted five known bugs in it that can be switched on and off.

## What I tried
- An agent that plays one persona at a time; there are five so far. It sees only the browser, never the app's code, and writes a browser test for each problem it finds.
- Two ways of building the agent. First I wrote the agent loop by hand, to learn what a framework does for you. Then I moved to an existing agent runtime, and tried a second framework for comparison.

## What worked, and how I checked
- **One strict rule for a finding.** A bug counts only if its test fails three times out of three.
- **Scoring with no AI judge.** Each proven test is run again against the app with no bugs on, and with each planted bug on by itself. A good test passes on the clean app and fails with exactly one planted bug. No model and no keyword matching decides the score.
- **Results over four full runs of 11 test cases.** Between runs I read the failures and improved the app and the prompts, so the later scores are not a blind test.

| Run | Cases passed | Planted bugs found | Wrong tests |
| --- | --- | --- | --- |
| First | 5 of 11 | 4 of 5 | 8 of 21 |
| Second | 6 of 11 | 5 of 5 | 2 of 19 |
| Third | 9 of 11 | 5 of 5 | 3 of 21 |
| Fourth | 11 of 11 | 5 of 5 | 0 of 18 |

- **The fourth run had a pass mark set in advance:** at least 4 of 5 planted bugs found, no wrong test, and every hunt finished. It passed. The 11 hunts took about 19 minutes and would cost about $5.25 at API prices.
- **It found real bugs nobody planted.** Seven in total, for example: a due date in the past could be saved through Edit, a task named with only invisible characters was saved as a blank task, and a space at the end of a search hid matching tasks. Three of these first looked like wrong tests in the third run; reading them showed the app was wrong, so I fixed the app.
- **One budget per hunt.** Exploring and test writing share one limit on cost and steps. If the model's usage limit is hit, the hunt stops with a clear error instead of being scored as "missed bugs".

## What I'd reuse
- A locked-down way to run the agent: only browser tools allowed, with limits on steps, cost and time.
- A sandbox for running tests the model wrote, so they cannot touch the rest of the machine.
- The "must fail every time" rule for accepting a finding.

## What I'd warn others about
- **A failing test is not proof of a bug.** "Fails three of three" shows the behaviour exists. It does not show the behaviour is wrong, or that the test is right. Always run the test against a good build too.
- **Check your own checker.** Our safety rule threw away correct tests, and a hunt that stopped early was scored as a pass. Both made the numbers look different from the truth.
- **"Browser only" does not mean "cannot see the code".** The app's JavaScript is served like any other page, so an agent with a browser can open and read it. Our hunt flags such visits and fails the case, but it does not block them.

## Docs and repo links
- Repo: local only, nothing pushed.
- In the repo: `README.md` (setup and how to run), `DECISIONS.md`, `GOTCHAS.md`, `REUSE.md`, and the four score reports in `docs/`.

## What I'll demo
- One command turns on all five planted bugs and starts a hunt. A visible browser explores the app as the keyboard-only persona (one of the five), the tests are written and run, and the report opens.
- I timed it twice: 2 min 55 s with 3 bugs proven, and 4 min 34 s with all 5. The number of bugs proven varies from run to run.
- Fallback if the live hunt misbehaves: run one saved test live and show it fail with the bug on.
