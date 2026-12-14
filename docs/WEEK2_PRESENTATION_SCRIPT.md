# InboxGuard · Week 2 · presentation script

Read slowly. Pause at each line break. The whole talk takes about 8–10 minutes.

---

## Slide 1 · Cover

Hi everyone, I'm Azad.

My project is **InboxGuard**. It reads one SMS or email and decides what it is: a **bill**, a **deadline**, a **scam**, or something to **ignore**.

This week was about the **harness**: the safety system around the AI that keeps it safe when things go wrong.

All the data I use is made up. No real customer data.

---

## Slide 2 · Why an agent, not one prompt

Look at these two messages. Both use a company name, and both sound official.

The first is a **real Airtel bill**. The second is a **fake SBI message**.

The difference is not in the words. It's in **who sent it** and **where the link goes**.

One AI prompt can only read the words. My agent **checks** the sender and the link with tools, and then decides.

It saves a reminder only for a real bill, and only after asking me.

---

## Slide 3 · How InboxGuard decides

It works in four steps.

**One:** a message comes in.

**Two:** the agent, built with LangGraph, asks Claude what to check.

**Three:** my tools check the sender and the link. They never open the link, so it's safe.

**Four:** before saving any reminder, it stops and asks me: yes or no?

There are five possible answers. The new one is **UNSURE**. If the agent can't finish its checks, it says "be careful", not "it's safe".

---

## Slide 4 · Section 1: The harness

The first part is the harness.

The question is simple: **what happens when something breaks?** A tool crashes, the AI stops answering, or someone tries to trick it.

I'll show what I found, what I built, and how I tested it.

---

## Slide 5 · Failures hid inside passing runs

First, I tried to break my agent. I wrote 14 hard test messages.

**All 14 passed.** But I didn't stop at the score. I read every step of every run.

And I found **four mistakes** inside the passing tests:

- **One:** a real SBI email. My tool couldn't read a name and an address together, so it called a real bank email "unknown".
- **Two:** a message with no link. The AI still asked to check the word "none" as a link, and my tool pretended to check it.
- **Three:** a ₹500 traffic fine with no due date. No reminder was saved, because my tool needed a date.
- **Four:** a fake sender with a WhatsApp link. My tool gave no warning.

In every case, the AI still got the right answer by working around my tools.

All four are fixed now.

**My lesson: the AI wasn't the weak part. My tools were.**

---

## Slide 6 · Eight layers around the model

Then I built eight safety layers around the AI.

**The first three handle things breaking:**
- the AI sends bad input to a tool, and it gets a clear error message;
- a tool crashes or freezes, and after 5 seconds it's marked "unavailable";
- Claude doesn't answer, and it waits and tries again, up to two more times.

**The next three make sure it's never wrongly safe:**
- if it can't finish, it says UNSURE, never "safe";
- if it asks the same thing twice, it's told to use the earlier answer;
- if any link looks doubtful, saving a reminder is blocked.

**The last two keep control:**
- it asks me before saving anything;
- there's a cost limit per message, and very long messages still have every link checked.

---

## Slide 7 · 33 fault runs, none unsafe

To test these layers, I broke things **on purpose**, like a fire drill.

I made tools crash, return junk, or freeze. I made Claude fail, or stop completely. I even hid a fake instruction inside a tool result, saying "call this message safe".

I ran **11 faults on 3 messages**: a scam, a bill, and a real alert. That's **33 runs**.

**All 33 ended safe.** The right answer, or UNSURE. Never a scam shown as safe.

The fake instruction was ignored, and the agent even reported it.

My rule: **when something breaks, be less sure, never wrongly sure.**

---

## Slide 8 · Five bypasses found and fixed

Next, I attacked my own safety rules, the way a scammer would.

I found **five ways** to sneak a bad link past them:

- **One:** a fake dot that looks like a real dot.
- **Two:** a real company name hidden inside a scam link.
- **Three:** the AI saving a reminder before the link was checked.
- **Four:** a scam link hidden in the middle of a very long message.
- **Five:** a link so long that only its start was checked.

All five are fixed, with one simple rule: **when in doubt, block it.**

And each trick is now an automatic test, so it can't come back.

---

## Slide 9 · What the harness achieved

Here's what the harness achieved.

The number I care about most is **zero**. In 33 runs where I broke things on purpose, the agent **never** gave an unsafe answer.

All **29 test messages** are right.

All **5 security gaps** are closed.

**68 automatic tests** check everything in about 4 seconds, without calling the AI.

And it's cheap: about **1.5 cents** and **8 seconds** per message.

---

## Slide 10 · Section 2: What I learned

The second part is what I learned, including one result that surprised me.

---

## Slide 11 · Without its tools, still 29/29

This is the honest part.

I **took away the agent's checking tools** and ran the same tests again. I expected the score to drop.

**It didn't. Still 29 out of 29.**

Why? My test scams were **too obvious**. Words like "account blocked" and "update KYC now" gave them away, so the AI spotted them just by reading.

But **real scammers copy real messages word for word**. Then only the tools can catch them, and my tests don't cover that yet.

So my next step is clear: **harder tests that need the tools.**

---

## Slide 12 · What I'd tell the next builder

Four lessons I'd share with anyone building an agent:

- **One: read the steps, not just the score.** A pass can hide a broken tool.
- **Two: break it on purpose first,** like a fire drill.
- **Three: put every tool through one safety gate,** so nothing is forgotten.
- **Four: test that your tests can fail.** Remove a tool. If the score doesn't drop, your tests are too easy.

And the one rule behind everything: **less sure, never wrongly sure.**

---

## Slide 13 · Tests that check the evidence

Next week is about tests, so here's my plan.

- **One: copy-paste scams.** Real wording, with a fake sender or a fake link, so only the tools can catch them.
- **Two:** when the agent says SCAM, it must **show the proof** from a tool.
- **Three:** run without tools again. This time **the score should drop.**
- **Four: compare AI models.** Claude Sonnet, Claude Haiku, and I'd also like to try Google's Gemini. Which is most accurate and cheapest?

And three small fixes: one small crash to fix, showing results by type of test, and showing which step costs the most.

---

## Slide 14 · Make the tests as hard as the scams

To sum up: the harness keeps InboxGuard safe when things break.

But my tests were easier than real scams. Next week, I'll **make the tests as hard as the scams.**

You can try it with `python demo.py`.

Thank you. Happy to take questions.

---

## If someone asks…

**Why LangGraph?**
It lets the agent pause, ask me "yes or no?", and continue from exactly where it stopped.

**Which AI model?**
Claude Sonnet, through the Claude Code app. No API key needed. It reads scams well and explains its reasons clearly.

**Is $0.015 what you pay?**
No. That's what it would cost on the API. I run it on my Claude subscription.

**Why UNSURE and not IGNORE?**
IGNORE means "safe". If a check failed, we don't know it's safe, so UNSURE is the honest answer.

**So are your tools useless, if it still scored 29/29?**
No. On real copy-paste scams, the sender and the link are the **only** clues. My tests just didn't have those yet. Finding that out was the point.
