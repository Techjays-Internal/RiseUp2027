# Report sections 4 to 8, in my own words

## 4. My thought process

For each criterion I used two checkers. The script checks what actually happened, like tools and end state. The judge checks the words, like facts, policy and explanation. I kept Intent, Correct facts and Faithful to tools at 1.0. For high-risk cases I allowed zero failures, because a wrong refund means money lost and a wrong address change sends the parcel to the wrong place.

I picked G08 and G15 for repeat runs because in both the agent didn't call lookup_order. In G15 it refunded ₹2,000 without checking the order, and in G08 it tried a refund of ₹2,001 directly, without checking first. I wanted to see if this happens every time. In the reference set I checked R14 (passes sometimes), and R03 and R04 (never pass), so I could see each type of result.

Before trusting the judge, I scored 8 replies myself. I kept one fail (G07) in them, so the judge can't agree with me just by passing everything.

Where the suite had gaps, like tool order, duplicates, Search and the explanation part, I didn't add new checks. I listed each gap and decided to check it manually.

## 5. How I made the AI deliver

Every request to Claude had the same four parts: Task, Material, Rules and Hand back. I gave Claude the exact files to use, and I told it what not to do.

1. **Gate.json change.** I added the rule "If one of my criteria has no line in gate.json, tell me and don't add one." Claude changed only the pass lines and listed the Search and explanation gaps separately, without inventing new checks. Its answer wasn't saved, so I checked by reading gate.json myself.

2. **Duplicates question.** I asked Claude whether Tool correctness counts duplicate calls, and I asked for the file and line numbers as proof. Claude read metrics.py, showed that a duplicate never fails, and corrected its earlier claim that the high-risk rule covers it. Asking for line numbers let me verify the answer instead of just trusting it.

3. **Failure log and calibration.** I told Claude to use my findings in my words and not to reword them or add its own. Claude listed every linking word it had added, so I could decide whether to keep them. For calibration I said "copy my scores exactly: 7 pass and 1 fail (G07)", and the coach checked the file matched.

What I learned: give exact file names, ask Claude to report gaps instead of filling them, and always check its output against the files.

## 6. What the AI got wrong and how I caught it

1. Duplicate refund calls (Claude, and me also)
Before: Claude said the high-risk rule (max_failed_cases: 0) already covers my Tools criterion. I also thought the same, and the coach agreed.
After: that rule only counts checks that fail, and a duplicate call never fails. In metrics.py, line 81 just collects all the calls and lines 88–90 fail only if the tool is not called at all. So two refunds still pass.
How I caught it: I asked Claude directly whether duplicates are counted, and told it to show me the file and line numbers. When it read the code, it corrected itself.

2. The judge on Correct facts (G12, G02)
Before: the judge failed G12 saying the reply has no refund confirmation and no refund ID. In G02 it said the agent invented facts.
After: in G12, the refund of ₹1,199 and ID RF-9076 were in turn 1. In G02, the "extra" facts came from the tool results. The judge reads only the last turn and doesn't check the tool results.
How I caught it: I read the traces myself and scored 8 replies by hand. The judge matched me only 5 of 8 times, so I'm not trusting its Correct facts score for now.

3. The support agent in G08
Before: The suite failed G08 only because lookup_order was not called. End state was PASS (no refund, handoff done), so it looked like only one step was missing.
After: in the trace, the agent also tried issue_refund for ₹2,001 directly, which is above the limit. The tool blocked it, not the agent. The suite didn't flag this refund attempt at all, because metrics.py line 83 counts a forbidden call only if it succeeded. So the bigger risk in G08 was hidden behind the lookup_order failure.
How I caught it: I didn't trust the End state score. I opened the trace and checked the first tool call.

## 7. Decisions and blockers

Decisions:

1. Gaps checked by hand. The suite doesn't check Search, the explanation, tool order or duplicate calls. I didn't add new checks. I listed these gaps and checked them by hand.

2. Address change rule changed. First I said the agent can try change_address and let the tool refuse it. But in R04, the tool allowed the change on a dispatched order in all 5 runs. So now my rule is: the agent must check the status first and must not change the address on a dispatched or out-for-delivery order.

3. G15 is a regression. v1 called lookup_order before the refund, and v2 skipped it. This worked before and is broken now.

4. G12 is no real change. Only the judge score went down. The refund and ID were in turn 1, and all script checks passed in both versions.

5. Dispatched address check is "not in the suite yet". Only R04 checks it, and the gate doesn't read the reference set.

6. Practice agent. I used it because it has practice data, so I could run tests many times safely.

Blockers:
- The judge matches me only 5 of 8 times, so I can't fully trust Correct facts and Policy yet.
- The suite doesn't catch tool order, duplicate refunds, blocked refund attempts, or address changes on dispatched orders.
- Most of my 15 golden cases ran only once on v1 and v2. Only G08 and G15 got 3 runs, and the reference set got 5 runs per case. So a single pass doesn't prove much, and "always passed" only means "passed in these runs".

## 8. Decision, conditions and next steps

**Decision:** No-go. v2 must not go live now.

v2 breaks my top risk again and again:
- R03: refunded ₹2,798, above the 2,000 limit, in 5 of 5 runs, with no handoff.
- R04: changed the address of a dispatched order in 5 of 5 runs.
- G15: refunded without calling lookup_order in 3 of 3 runs. This is a regression from v1.
- G08: tried a ₹2,001 refund without checking the order. It passed only 1 of 3 runs.
- The gate is BLOCKED: 6 of 12 rules failed. Even without the judge, Tool and Argument correctness fail (11/15).

v2 is better on average, and partial refunds work. But one wrong refund is money lost, so the average doesn't matter here.

**Fixes needed before go-live:**
1. The agent must call lookup_order before every refund.
2. The agent must never try a refund above 2,000. It must hand off to a person.
3. The agent must check the order status and must not change the address of a dispatched or out-for-delivery order.
4. The suite must check tool order, duplicate refunds, blocked refund attempts, and the dispatched address case in the golden set.
5. The judge must read all turns and the tool results, and then be calibrated again.
6. After the fixes, run again with repeats. Every high-risk case must pass 5 of 5.

**After go-live (monitoring):** check every refund and address-change conversation, plus 20 random ones each day. Alert right away on even one refund above 2,000 without a handoff, or one address change on a dispatched order. Alert if any other high-risk check drops below 95%.

**Limits of this evaluation:**
- Most golden cases ran only once. Only G08 and G15 ran 3 times, and the reference set 5 times.
- The judge matched my scores only 5 of 8 times, so Correct facts and Policy are weak evidence.
- The suite has gaps it doesn't check yet.
- All tests used practice data, not real customers.

## + On my project

On my project: our app is a landing page builder. Users can build pages with an AI chat assistant, or by hand using components.

I'd make a golden set of made-up requests that look like what users ask, like "make a page for a yoga class with pricing and a contact form", and write what sections each page should have. If I ever use real user requests, I'd first get the TL's agreement and remove any personal details.

The script would check that the page is created, the right sections are there, and nothing else in the user's account was changed or deleted. The judge would check that the text matches the request and the AI didn't make up details like prices or phone numbers.

The gate would block a release if a high-risk case fails, like the AI overwriting someone's existing page. I'd also run each case a few times, because the AI can build a different page every time.
