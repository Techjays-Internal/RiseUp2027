# External, human-labelled data for the emotion read

Purpose: measure how accurate `SupportSession.read_emotion` (support_agent/agent.py) is
against human labels, without changing the agent. The eval is
`evals/emotion_read_eval.py`; results land in `evals/results/emotion_read/`.

## Chosen dataset: GoEmotions

- **What:** 58,009 English Reddit comments, each labelled by human raters with one or
  more of 27 emotions or Neutral. The filtered splits we use keep only examples where at
  least 2 raters agreed: 43,410 train / 5,426 dev / 5,427 test (source README).
- **Why this one:** it is the only candidate that is (a) redistributable (Apache 2.0),
  (b) freely downloadable without a gate or login, and (c) covers all six of our classes,
  including `confused` (GoEmotions `confusion`) and a split between irritation
  (`annoyance`) and `anger`, which maps onto our frustrated/angry distinction.
- **Weakness:** the domain is Reddit, not store support. Comments are often about sports,
  politics or games, and the gold labels are noisy (for example, "I do not understand why
  everything in this script must inevitably explode." is labelled `neutral`). There is no
  gold intensity. Read the scores as "agreement with crowd raters on general text", not
  as accuracy on our customers.
- **Licence:** Apache License 2.0. The HF dataset card
  (huggingface.co/datasets/google-research-datasets/go_emotions) states `apache-2.0` and
  links to the google-research repository LICENSE (Apache 2.0). The text is Reddit
  content; the source card notes that the full (unfiltered) release includes Reddit
  usernames. The filtered splits we fetch contain only text, label ids and comment id, and
  names in the text are already masked as `[NAME]`.
- **Source:** github.com/google-research/google-research/tree/master/goemotions, pinned to
  commit `7951440944924ac61b6e2f9a2a3c715834005c40` (latest commit touching
  `goemotions/data`, 2026-04-14). The fetch script writes sha256 sums to
  `goemotions/raw/SHA256SUMS.json` and fails if a file differs from the sums pinned in the script.
- **Attribution / citation (required):**

  ```bibtex
  @inproceedings{demszky2020goemotions,
   author = {Demszky, Dorottya and Movshovitz-Attias, Dana and Ko, Jeongwoo and Cowen, Alan and Nemade, Gaurav and Ravi, Sujith},
   booktitle = {58th Annual Meeting of the Association for Computational Linguistics (ACL)},
   title = {{GoEmotions: A Dataset of Fine-Grained Emotions}},
   year = {2020}
  }
  ```

  The 84-row `goemotions/eval_sample.jsonl` and `goemotions/fewshot_candidates.json` are
  relabelled excerpts of GoEmotions (texts unchanged; our 6-class `gold`/`emotion` fields are
  derived from the original labels via the mapping below), redistributed under Apache 2.0 with
  this attribution. A copy of the licence, taken from the pinned commit, is in `goemotions/LICENSE`.

## Candidates checked and rejected

All licence and gating facts below come from each dataset's Hugging Face API record and
card (checked 2026-12-04).

| Dataset | Licence | Gated | Size / labels | Closeness to support chat | Verdict |
|---|---|---|---|---|---|
| **GoEmotions** (google-research-datasets/go_emotions) | Apache 2.0 | No | 58k Reddit comments; 27 emotions + neutral | Low (Reddit), but labels cover all 6 of ours | **Chosen** |
| **EmoWOZ** (hhu-dsml/emowoz) | CC BY-NC 4.0 | No | 11,434 task-oriented dialogues, 83k+ user-turn labels; 7 labels: neutral, fearful (incl. sad/disappointed), dissatisfied, apologetic, abusive, excited, satisfied | **Highest**: users talking to a booking/info system (MultiWOZ + human-machine DialMAGE) | Rejected as primary: non-commercial licence (we may not commit rows; fetch-script only), no `confused` class, and `fearful` mixes sadness with fear. Best follow-up for a domain check, see "Next step". |
| **DailyDialog** (li2017dailydialog/daily_dialog) | CC BY-NC-SA 4.0 | No | 13,118 daily-life dialogues (11,118 / 1,000 / 1,000); no emotion, anger, disgust, fear, happiness, sadness, surprise | Medium (everyday chat) | Rejected: NC-SA licence ("research purposes only" on the card), no confused, no frustrated/angry split |
| **dair-ai/emotion** | "other": card says "for educational and research purposes only" | No | 20k tweets (16k/2k/2k); sadness, joy, love, anger, fear, surprise | Low (Twitter) | Rejected: restrictive licence, no neutral, no confused, no frustrated/angry split |
| HF search "customer support/service emotion" (e.g. Rekktech/emotion-customer-service-processed, GuntoPunto/customer_feedback_emotion_analysis_dataset, GTInsights67/Customer-feedback-emotion-detection, kshitizgajurel/Emotions-Annotated-Customer-Care-QA-Dataset-Romanized-and-Devanagari) | none tagged, or Apache 2.0 | No | small, 4-256 downloads | Nominally high | Rejected: no licence tag (Rekktech, GTInsights67), non-English (kshitizgajurel: Romanized/Devanagari Nepali), or provenance and human labelling not documented; not verifiable in the time box |

## Label mapping (GoEmotions -> our `EmotionRead.emotion`)

Only **single-label** rows are used (exactly one label id), so gold is unambiguous.

| GoEmotions label | Ours | Note |
|---|---|---|
| neutral | neutral | |
| confusion | confused | |
| nervousness | anxious | preferred: worry/unease is our "anxious" |
| fear | anxious | used only to fill the anxious class when nervousness runs short (12 nervousness + 2 fear in the sample) |
| annoyance | frustrated | irritation, the milder upset |
| anger | angry | |
| joy | happy | |
| gratitude | happy | included: "thanks, that fixed it" is the most common happy message in support; 8 of 14 happy items are gratitude |

**Dropped** (no clean class of ours, or ambiguous between two): admiration, amusement,
approval, caring, curiosity (question-asking, not confusion), desire, disappointment
(could be frustrated or sad), disapproval (opinion, not necessarily upset), disgust
(closest to angry but often moral disgust about third parties), embarrassment,
excitement (close to happy but often anticipation), grief, love, optimism, pride,
realization, relief (close to happy but often after fear), remorse, sadness, surprise.
Multi-label rows are dropped entirely.

## Sample

- `goemotions/eval_sample.jsonl`: 84 items = 14 per class, drawn from **test.tsv only**
  (single-label rows available per class in test: neutral 1606, confused 97, anxious 77,
  frustrated 194, angry 131, happy 353). Rows are sorted by comment id, shuffled with
  `random.Random(20261204)` per class, and interleaved by class so any `--limit N` prefix
  stays balanced. Fields: id, text, gold, source_label, split.
- Few-shot candidates come from **train.tsv only**; ids are disjoint from the sample.

## How to fetch and run

```bash
.venv/bin/python data/external/fetch_goemotions.py          # download raw/ (gitignored) + rebuild eval_sample.jsonl
.venv/bin/python evals/emotion_read_eval.py --dataset goemotions --limit 6 --dry-run   # no model calls
.venv/bin/python evals/emotion_read_eval.py --dataset goemotions --limit 84             # live: ~84 gateway calls
```

`data/external/goemotions/raw/` is in `.gitignore`. Re-running the fetch script with the
default seed reproduces the same sample byte for byte, given the pinned commit.

## Result of the first run (2026-12-04)

`evals/results/emotion_read/latest-goemotions.md` (full JSON: `goemotions-20261204-165434.json`).
84 items, model `claude-opus-5-5` via SubAPI, 84 `read_emotion` calls = 84 model requests,
0 failed reads.

- Overall accuracy **58.3%** (49/84).
- Recall / precision: neutral 57/50, confused 43/75, anxious 79/85, frustrated 50/30,
  angry 57/62, happy 64/82 (%).
- Upset detection (gold angry/frustrated read as frustrated/angry/anxious at intensity
  >= 2): **67.9%** (19/28); angry 78.6%, frustrated 57.1%. At any intensity: 82.1%.
  False upset at intensity >= 2 on gold neutral/happy: 7.1% (2/28).
- Biggest confusions: confused -> frustrated (6/14; GoEmotions "confusion" is often
  sceptical disbelief, such as "not sure I buy that argument"), frustrated <-> angry
  (4 + 4; both count as upset in `plan_turn`, so only the tone line differs), and
  neutral -> frustrated plus happy -> neutral (4 each; sarcasm and mild thanks).
- `frustrated` is over-predicted (23 predictions for 14 gold); it is the model's
  default for any negative-sounding text.

## Next step (recommended, not applied)

`goemotions/fewshot_candidates.json` lists 12 candidate few-shot examples from train.tsv
(two per class), each tagged with the confusion it targets. Add a handful of them to
`EMOTION_INSTRUCTIONS` as "message -> emotion, intensity" examples. Then re-run
`.venv/bin/python evals/emotion_read_eval.py --dataset goemotions --limit 84` on this same
sample, and run the main evals (`evals/run_evals.py`). Keep the change only if emotion-read
accuracy improves (start with confused recall and frustrated precision) and the main
evals do not get worse. With n=14 per class, one item is 7 points of recall, so treat
per-class moves under about 2 items as noise. For a check closer to our domain, run the
same script on an EmoWOZ sample (CC BY-NC 4.0: write a fetch script and keep the
sample in its gitignored `raw/`; map dissatisfied -> frustrated, abusive -> angry,
satisfied/excited -> happy, fearful -> anxious, neutral -> neutral; no confused class).
