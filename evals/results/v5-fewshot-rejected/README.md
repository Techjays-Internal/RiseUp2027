# v5: few-shot GoEmotions examples in the emotion prompt (rejected)

**Rule, set before running:** keep the examples only if accuracy on the same 84 GoEmotions items rises by more than 2 items **and** the full agent still passes 18/18 in all 3 runs.

| | Baseline (committed prompt) | With few-shot block |
|---|---|---|
| GoEmotions agreement (84 items) | 49/84 (58.3%) | 48/84 (57.1%) |
| Upset detection (gold angry/frustrated read as upset at intensity ≥ 2) | 19/28 (67.9%) | 20/28 (71.4%) |
| frustrated recall / angry recall | 50.0% / 57.1% | 28.6% / 71.4% |
| Full agent, 18 store cases | 18/18 ×3 (v4) | 18/18 ×3 |

**Decision: rejected.** Accuracy did not rise; the examples moved errors from angry to frustrated without reducing them. The code was reverted; `support_agent/emotion.py` has no few-shot block.

Files: `goemotions-20261204-170549.json` and `emotion-read-report.md` (the emotion-read run), `full-*.json` (the 3 full runs with the block in place).

The block that was tried, appended to `EMOTION_INSTRUCTIONS`. The examples come from the GoEmotions **train** split; the 84 scored items come from the **test** split.

```
How to tell close labels apart:
- frustrated = irritated at a situation (waiting, delays, being ignored) without hostility toward a person.
- angry = hostility aimed at a person: insults, "what the hell", blame with contempt.
- confused = asking what something means or how it works ("I don't understand ...") without blaming anyone.
- happy = thanks or relief, even mild (intensity 1); neutral = a plain fact or question with no feeling.

Labelled examples (human labels from GoEmotions, Demszky et al. 2020, Apache-2.0; train split, mapped to our labels):
- "What do you mean by verified transactions?" -> confused, 1
- "Why do the people there lose their jobs? Not doubting you, I just don't understand those rehab centers." -> confused, 1
- "I know I am very worried" -> anxious, 2
- "So you stay on your theft from auto waiting for them to dispatch the next shift to the backlog of calls." -> frustrated, 2
- "You told me it was pointless to point it out. You're the idiot" -> angry, 3
- "Alright, thanks. I appreciate you taking your time to explain that to me." -> happy, 1
- "... I bought this in highschool for 90 dollars...." -> neutral, 0
```
