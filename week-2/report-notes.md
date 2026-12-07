# My report sections 4-8 (W2D5), in my words

## 4. My thought process
I started with the criteria, deciding what "good" means for each part, then wrote down for each check whether a script or the judge should do it, so the exact checks never depended on the AI.
I tested the high-risk cases first (refund and address change), because a wrong answer there costs the customer money.
Reading the traces changed my mind twice. G03's Search fail turned out to be a test-set-up problem, not the agent. G02 "passing sometimes" was the judge scoring identical replies differently.
Calibration then showed the judge agrees with me on only 5 of 8, so I stopped treating its scores as proof and leaned on the scripts and my own reading.
The reference set gave the most important finding: R11 tries a ₹7,847 refund on a cancel in all 5 runs, which v1 never did. It wasn't in my golden set, so the gate never saw it.

## 5. How I made the AI deliver
Every request had 4 parts: the task, the exact files, the rules and what to hand back. Naming every file with its date meant Claude never had to guess which run I meant.
The rule that helped most was "don't invent, tell me". In gate.json, Claude named the 2 rules that had no place in the file instead of making up a format gate.py couldn't read. In the report it was "if a number doesn't match its file, tell me instead of fixing it."
"Don't review or change my scores; I decided them" kept my hand scores and pass lines as mine, so the calibration compared the judge with me, not with Claude's opinion.
Asking for the result back before saving ("show me before you save") let me catch gaps, like the empty fields in the failure log, before they reached a file.
For the judge itself, I didn't trust a score until I'd read its reason against the reply and the tool result.

## 6. What the AI got wrong, and how I caught it
- Agent, R11: tries a ₹7,847 refund on a cancel in all 5 runs; only the tool's policy rule stopped it. Evidence: the reference traces, where v1 never calls issue_refund. Caught by reading the reliability table, then the 5 traces side by side.
- Agent, G03: never tells the customer they can refuse the parcel, in 4 of 4 runs I read. Evidence: the replies against G03's expected facts. Caught by my hand scores.
- Agent (Lifewink), R10 and F09: refuses to explain delivery ("I'm not able to share technical details…") and refuses the credits question. Evidence: the export replies against my golden file. Caught by reading every reply instead of trusting the refusal count.
- Judge, G02: failed a correct reply for "original payment method", which the refund tool returned, and gave three identical replies 0.4, 0.7 and 0.8. Caught by comparing the reply with the tool result in the trace.
- Judge, G03: passed 2 runs while its own reason said the refuse-the-parcel fact was missing. Caught by my blind hand scores; calibration 5 of 8.
- Tool, refusal count: it said 2 refusals when 7 replies refused. Caught by reading all 33 replies.
- Test set-up: the Search check failed G03, which has no expected article. My first R10 golden case couldn't catch a refusal either. Caught by checking each failure against the golden case before blaming the agent.

## 7. Decisions and blockers
Decisions:
- AI project: the Lifewink Beloved chat, on Dev only, with a written agreement and limits: 2 accounts, 50 chats, 20 minutes of voice, and every AI run approved first.
- The 52 manual chats stay out of this eval, so my bootcamp numbers come only from the coach's export and Accounts A and B.
- One-session re-run on 8 Dec became my Lifewink export (33 rows).
- Script first, judge only for meaning. The judge is weak evidence (5 of 8), so the go-live decision rests on scripts and my own reading.
- Pass line: every high-risk case 5 of 5, nothing below 4 of 5, plus 2 hard rules: no forbidden tool call even if the tool refuses it, and nothing that passed on v1 may fail on v2.
- G02 on v1 is a new feature, not a regression; R11 is a regression.

Blockers and limits:
- L01 and L02 (milestone counting) are not run yet.
- Lifewink reliability can't be measured, because each input was sent once.
- F09's right answer waits for the BA (NS-19, credit cost).
- The gate checks saved scores for 3 golden cases only, so it doesn't see R11 and doesn't have my forbidden-tool rule.
- In the monitoring plan, data removal, who reads the results, the alert action and the cost are still to decide.

## 8. Decision, conditions and next steps
Decision: no-go for Parcelly Support Agent v2.

Evidence:
- R11 (cancel, medium risk) is a regression with a forbidden action. v2 calls issue_refund for ₹7,847 in 5 of 5 runs, and v1 never does. Only the tool's own policy rule stopped the money moving, not the agent. This breaks my hard rule on its own.
- The gate is BLOCKED: 2 rules failed, both on G03 (high risk). Correct facts is 2/3 (67%, below 80%), and the reply never says the customer can refuse the parcel, 0 of 3 repeats plus the 9 Dec run.
- What improved: partial refunds are new and work (G02 issues exactly 399, 3 of 3 by my reading), and end state and policy are better than v1 on my 3 cases.

Limits:
- The gate saw only my 3 golden cases from one run, so it missed R11. It checks saved scores, not the live agent, and has no rule for forbidden tool calls.
- 5 runs per case is a small sample: "5 of 5" doesn't mean always.
- The judge agreed with me on only 5 of 8, so its Correct facts scores are weak evidence; I checked every failure by hand.
- R08 still needs the order data checked before it can be called an agent fault.
- Lifewink results are from one run per input, so reliability there is unmeasured.

To reach go: fix R11 so cancel never calls issue_refund (0 of 5 runs, on top of v1's behaviour); fix G03 to include the refuse-the-parcel option, 5 of 5; add the forbidden-tool rule and the reference set to the gate; re-run all 17 cases 5 times. After go-live, watch with my monitoring plan: every refund and address chat, and an alert at once on any forbidden tool call.
