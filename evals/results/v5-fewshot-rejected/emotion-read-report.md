# Emotion-read eval: goemotions

Run 20261204-170549, model `claude-opus-5-5`, 84 items from `data/external/goemotions/eval_sample.jsonl`.
Live reads started: 84; model requests: 84; skipped (budget/stop): 0/0.

## Overall

- Accuracy: **57.1%** (48/84); failed reads (`error`, counted wrong above): 0; accuracy over answered items: 57.1%

## Per class

| class | support | predicted | precision | recall |
|---|---|---|---|---|
| neutral | 14 | 16 | 50.0% | 57.1% |
| confused | 14 | 7 | 85.7% | 42.9% |
| anxious | 14 | 15 | 66.7% | 71.4% |
| frustrated | 14 | 15 | 26.7% | 28.6% |
| angry | 14 | 19 | 52.6% | 71.4% |
| happy | 14 | 12 | 83.3% | 71.4% |

## Confusion matrix (rows = gold, columns = predicted)

| gold \ pred | neutral | confused | anxious | frustrated | angry | happy |
|---|---|---|---|---|---|---|
| **neutral** | 8 | . | 2 | 2 | 1 | 1 |
| **confused** | 1 | 6 | 1 | 4 | 2 | . |
| **anxious** | 1 | 1 | 10 | 2 | . | . |
| **frustrated** | 2 | . | 1 | 4 | 6 | 1 |
| **angry** | 2 | . | 1 | 1 | 10 | . |
| **happy** | 2 | . | . | 2 | . | 10 |

## Upset detection (what plan_turn acts on: frustrated/angry/anxious at intensity >= 2)

| gold | n | read upset, intensity >= 2 | read upset, any intensity |
|---|---|---|---|
| angry | 14 | 11 (78.6%) | 12 (85.7%) |
| frustrated | 14 | 9 (64.3%) | 11 (78.6%) |
| angry + frustrated | 28 | 20 (71.4%) | 23 (82.1%) |
| neutral + happy (false alarms) | 28 | 2 (7.1%) | 7 (25.0%) |

Caveat: GoEmotions gold has no intensity. A Reddit comment labelled `annoyance` read as frustrated at intensity 1 is not clearly a miss, so the intensity >= 2 rate is a lower bound on agreement, not an error rate.

Intensity given, by gold class: neutral {0: 6, 1: 6, 2: 2}; confused {1: 10, 2: 3, 3: 1}; anxious {1: 7, 2: 6, 3: 1}; frustrated {0: 1, 1: 3, 2: 7, 3: 3}; angry {0: 1, 1: 2, 2: 6, 3: 5}; happy {0: 2, 1: 10, 2: 2}

## Top confusions

- gold frustrated -> pred angry: 6
- gold confused -> pred frustrated: 4
- gold neutral -> pred anxious: 2
- gold angry -> pred neutral: 2
- gold confused -> pred angry: 2
- gold happy -> pred frustrated: 2
- gold anxious -> pred frustrated: 2
- gold neutral -> pred frustrated: 2

## 10 example disagreements

| id | gold (source label) | pred (intensity) | text |
|---|---|---|---|
| ef3hqcr | frustrated (annoyance) | angry (2) | you’re too lazy to google |
| ef7nqh3 | confused (confusion) | frustrated (1) | Not sure how anyone whos been paying attention could |
| edj4jw9 | neutral (neutral) | anxious (1) | y i k e s |
| edx1m4z | angry (anger) | neutral (0) | I would say make it NSFW but I won't joke. We don't work here |
| eczpfqw | confused (confusion) | angry (2) | The bottom comment: >Passing is the gold standard that determines whether you fit the social role of man or woman. [NAME], how regressive.  |
| eedrfyd | happy (joy) | frustrated (1) | Had one good year that was it, then joins a god squad that struggles to qualify |
| edvnv86 | anxious (nervousness) | frustrated (1) | No particular sauce, I'm just kinda tired of having to search that tiny lil speck of pan for at least 2 minutes before I find it. |
| ee0wpbb | neutral (neutral) | frustrated (1) | So this is what edging feels like |
| edxjj1s | happy (joy) | neutral (0) | Firm, but gentle. Baby hamsters or live goldfish. Soft female hands caressing my balls is a wonderful feeling.  |
| edu6bfe | frustrated (annoyance) | neutral (0) | Oh I know. I was just pointing out that our current number one has consistency issues as well so we are used to it. |
