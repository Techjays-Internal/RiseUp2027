# Emotion-read eval: goemotions

Run 20261204-165434, model `claude-opus-5-5`, 84 items from `data/external/goemotions/eval_sample.jsonl`.
Live reads started: 84; model requests: 84; skipped (budget/stop): 0/0.

## Overall

- Accuracy: **58.3%** (49/84); failed reads (`error`, counted wrong above): 0; accuracy over answered items: 58.3%

## Per class

| class | support | predicted | precision | recall |
|---|---|---|---|---|
| neutral | 14 | 16 | 50.0% | 57.1% |
| confused | 14 | 8 | 75.0% | 42.9% |
| anxious | 14 | 13 | 84.6% | 78.6% |
| frustrated | 14 | 23 | 30.4% | 50.0% |
| angry | 14 | 13 | 61.5% | 57.1% |
| happy | 14 | 11 | 81.8% | 64.3% |

## Confusion matrix (rows = gold, columns = predicted)

| gold \ pred | neutral | confused | anxious | frustrated | angry | happy |
|---|---|---|---|---|---|---|
| **neutral** | 8 | . | 1 | 4 | . | 1 |
| **confused** | . | 6 | 1 | 6 | 1 | . |
| **anxious** | 1 | 1 | 11 | 1 | . | . |
| **frustrated** | 1 | 1 | . | 7 | 4 | 1 |
| **angry** | 2 | . | . | 4 | 8 | . |
| **happy** | 4 | . | . | 1 | . | 9 |

## Upset detection (what plan_turn acts on: frustrated/angry/anxious at intensity >= 2)

| gold | n | read upset, intensity >= 2 | read upset, any intensity |
|---|---|---|---|
| angry | 14 | 11 (78.6%) | 12 (85.7%) |
| frustrated | 14 | 8 (57.1%) | 11 (78.6%) |
| angry + frustrated | 28 | 19 (67.9%) | 23 (82.1%) |
| neutral + happy (false alarms) | 28 | 2 (7.1%) | 6 (21.4%) |

Caveat: GoEmotions gold has no intensity. A Reddit comment labelled `annoyance` read as frustrated at intensity 1 is not clearly a miss, so the intensity >= 2 rate is a lower bound on agreement, not an error rate.

Intensity given, by gold class: neutral {0: 5, 1: 7, 2: 2}; confused {1: 10, 2: 4}; anxious {1: 8, 2: 6}; frustrated {0: 1, 1: 4, 2: 7, 3: 2}; angry {1: 3, 2: 7, 3: 4}; happy {0: 2, 1: 10, 2: 2}

## Top confusions

- gold confused -> pred frustrated: 6
- gold neutral -> pred frustrated: 4
- gold happy -> pred neutral: 4
- gold frustrated -> pred angry: 4
- gold angry -> pred frustrated: 4
- gold angry -> pred neutral: 2
- gold happy -> pred frustrated: 1
- gold anxious -> pred frustrated: 1

## 10 example disagreements

| id | gold (source label) | pred (intensity) | text |
|---|---|---|---|
| eczpfqw | confused (confusion) | frustrated (1) | The bottom comment: >Passing is the gold standard that determines whether you fit the social role of man or woman. [NAME], how regressive.  |
| edj4jw9 | neutral (neutral) | frustrated (1) | y i k e s |
| edqugi0 | happy (gratitude) | neutral (1) | Good point. Thank you. My condolences for your own loss. |
| edwz3b6 | frustrated (annoyance) | angry (2) | >if your car is so great why do you have to fill it with petrol all the time This is how stupid you sound |
| eezsr2a | angry (anger) | frustrated (2) | Soooo [NAME] is f**ked |
| edx1m4z | angry (anger) | neutral (1) | I would say make it NSFW but I won't joke. We don't work here |
| eedrfyd | happy (joy) | frustrated (1) | Had one good year that was it, then joins a god squad that struggles to qualify |
| edvnv86 | anxious (nervousness) | frustrated (1) | No particular sauce, I'm just kinda tired of having to search that tiny lil speck of pan for at least 2 minutes before I find it. |
| ee1za9n | neutral (neutral) | anxious (2) | He’s had nightmares ever since the storm |
| efg3j94 | confused (confusion) | angry (2) | If a woman forces a man's penis into her vagina, that ABSOLUTELY IS a crime. Not sure what you're smoking.  |
