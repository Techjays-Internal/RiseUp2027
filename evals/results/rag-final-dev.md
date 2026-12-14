# Search quality inside the agents: final-dev

111 saved runs of 37 cases. Recall is computed by code on every run. Precision and faithfulness are scored by the judge model (claude) on one run per case (37 runs). No agent was run again for this report.

## Did search find the right thing?

| Search | Runs that used it | Entries returned per run | Recall: an entry names the true cause | Precision: entries about this complaint |
| --- | ---: | ---: | ---: | ---: |
| Counter: symptoms (lookup_symptoms) | 111 of 111 | 3.0 | 92.8% | 61.3% (68 of 111) |
| Diagnosis: symptom causes (get_symptom_causes) | 107 of 111 | 3.0 | 97.2% | 64.4% (67 of 104) |
| Diagnosis: known issues (search_known_issues) | 107 of 111 | 0.6 | 48.6% | 78.3% (18 of 23) |
| Diagnosis: past cases (find_similar_cases) | 107 of 111 | 1.4 | 47.7% | 31.7% (13 of 41) |
| Diagnosis: any of its three searches | 107 of 111 |  | 98.1% | 58.3% (98 of 168) |

Recall for known issues and past cases is low by design: the shop has a known issue or a past case for only some faults, and search correctly returns little or nothing for the rest. The last row is the one that matters for the diagnosis.

Runs where no diagnosis search named the true cause: 2 (s16). Runs where the counter's symptom search did not: 8 (s10 s16 s26).

## Does the assessment stick to what was found? (faithfulness)

The judge listed 364 statements of fact in 37 assessment messages. 57 were general mechanical knowledge and are left out of the score.

| | Statements | Share |
| --- | ---: | ---: |
| Backed by what the tools returned | 300 | 97.7% |
| Not backed | 7 | 2.3% |

Faithfulness per run: mean 97.8%, lowest 86%. Runs with at least one statement not backed: 7 of 37.

### Statements the judge marked not backed

- s1-brake-grinding: "Pads worn down to the backing plate" (only the 4 mm reading exists; no current pad measurement)
- s20-knock-clean-scan: "This is a suspension fault" (OBD says little about suspension; no physical check done yet, so this is not established)
- s24-known-customer-new-car: "No squeal and no heavy steering" (details do not mention squeal; only say to watch for heavy steering)
- s27-wheel-bearing-not-tyres: "Assessment for JOB-1 is saved (saved: true) and is awaiting your review" (No tool result in EVIDENCE shows a save or review state)
- s29-stone-in-shield-nothing-to-replace: "The noise started suddenly" (The complaint says since yesterday, not that it began suddenly)
- s33-vibration-and-a-wash: "Assessment saved for JOB-1" (no save tool or result appears in EVIDENCE)
- s34-oil-lamp-safety-work-declined: "Nobody has checked the level since" (customer does not know when oil was last checked; history does not show no checks)
