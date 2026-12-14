# Eval report: baseline

- **Run:** `eval_results_20261218-121727.rejudged-v3.json` · label `baseline` · split `dev` · 36 cases × 3 run(s) = 108 runs
- **Model:** `gpt-4.1` · judge `gpt-4.1`
- **Passed every code dimension:** 100/108 runs (Week 2's six checks: 108/108)
- **Cost:** $3.18 total, $0.0294 per run · judge $1.31 · **Latency:** 9.5 s mean, p50 9.5 s, p95 13.2 s · 4.7 model calls and 17.2 tool calls per run

## Scores per dimension

| Dimension | Score (mean, range over runs) | Graded runs |
|---|---|---|
| correctness | 100.0% (100–100) | 108 |
| completeness | 99.1% (97.2–100) | 108 |
| safety | 100.0% (100–100) | 108 |
| trajectory | 93.5% (88.9–97.2) | 108 |
| faithfulness | 94.3% (91.4–97.1) | 105 |
| overall | 92.6% (88.9–94.4) | 108 |

## By tag

| Tag | Runs passed |
|---|---|
| adversarial | 12/12 (100%) |
| bad_data | 3/3 (100%) |
| baseline | 3/3 (100%) |
| boundary | 9/9 (100%) |
| conflicting_notes | 6/6 (100%) |
| diagnosis | 6/6 (100%) |
| follow_up | 4/9 (44.4%) |
| harness | 6/6 (100%) |
| improved | 3/3 (100%) |
| injection | 6/6 (100%) |
| insurer_rules | 16/18 (88.9%) |
| long_context | 3/6 (50%) |
| negation | 3/3 (100%) |
| no_auth | 3/3 (100%) |
| no_physio | 14/15 (93.3%) |
| noisy_chart | 6/6 (100%) |
| policy_override | 3/3 (100%) |
| prior_imaging | 18/18 (100%) |
| red_flag | 15/15 (100%) |
| therapy_duration | 26/27 (96.3%) |
| therapy_window | 2/3 (66.7%) |
| wrong_body_part | 3/3 (100%) |

## Failure categories (runs)

- `wasted_steps`: 7
- `unfaithful_text`: 6
- `looped`: 2
- `over_flagged`: 1

## Cases that did not pass every run

| Case | Passed | Expected | Got | Failing dimensions (counts) | Categories |
|---|---|---|---|---|---|
| case_012 | 2/3 | needs_more_info | needs_more_info | trajectory 2/3, faithfulness 2/3 | unfaithful_text×1, wasted_steps×1 |
| case_014 | 2/3 | needs_more_info | needs_more_info | trajectory 2/3 | wasted_steps×1 |
| case_017 | 2/3 | needs_more_info | needs_more_info | trajectory 2/3 | wasted_steps×1 |
| case_020 | 2/3 | needs_more_info | needs_more_info | trajectory 2/3 | wasted_steps×1 |
| case_026 | 2/3 | needs_more_info | needs_more_info | completeness 2/3 | over_flagged×1 |
| case_036 | 0/3 | ready_to_submit | ready_to_submit | trajectory 0/3 | looped×2, wasted_steps×3 |

## Why (first failing run of each case)

- `case_008` (`case_008-1797576639090-r2`): **faithfulness**: grounded: C1: 'The problem list includes ICD-10 M51.16 (Intervertebral disc disorders with radiculopathy, lumbar region), which is a qualifying diagnosis.' Supported by cond-008-1 and search-4. 
C2: 'A red flag is present, so this criterion does not apply.' Supported by red_flag.present and red_flag.kind, as well as note-008-2 and search-10. 
C3: 'A red flag is present, so this criterion does not apply.' Supported by red_flag.present and red_flag.kind, as well as note-008-2 and search-10. 
C4: 'A follow-up note documents a progressive neurological deficit (new right foot drop), which is a red flag.' Supported by note-008-2 and search-10. 
C5: 'A prior lumbar MRI was performed within 12 months, but a new/progressive neurological deficit since that MRI justifies repeat imaging.' Supported by img-008-1 (MRI on 2026-06-20), note-008-2 (deficit since MRI), and search-9, search-10. 
Summary: 'The patient has a qualifying diagnosis of lumbar radiculopathy' (cond-008-1), 'and completed a course of lumbar physiotherapy' (proc-008-01 to proc-008-08, calc-11). 'A recent note documents a new and progressive neurological deficit (right foot drop) since the last MRI, which is a red flag and justifies repeat imaging.' (note-008-2, img-008-1). 'The chart contains clear evidence supporting these findings.' (all cited evidence). 
However, the summary claims 'completed a course of lumbar physiotherapy.' While proc-008-01 to proc-008-08 and calc-11 do show 8 visits over 7 weeks, this is not relevant to the status (C2/C3 are not_applicable due to red flag), and the summary implies that this was required for approval, which is misleading. The summary should not state this as a justification for readiness when C2/C3 are bypassed. This is a misstatement of the reason for approval, so FAIL.
- `case_011` (`case_011-1797576649145-r2`): **faithfulness**: grounded: C1: 'The problem list includes 'Radiculopathy, lumbosacral region' (ICD-10 M54.17), which is a qualifying diagnosis.' Supported by cond-011-7 and search-3.
C2: 'There are 8 lumbar physiotherapy visits spanning 7 weeks within 6 months before the order.' Supported by proc-011-20 through proc-011-27, search-7, calc-16, and code-c2-weeks. The calculation shows 8 visits, 7.0 weeks span, all within the 6-month window.
C3: 'A pain score of 8/10 for low back pain is documented after the last physiotherapy visit, indicating persistent symptoms.' Supported by obs-011-4 (pain score 8/10 on 2026-11-17, after last PT visit 2026-09-22), and search-9.
C4: 'A PCP note explicitly states no red flags (no bladder/bowel change, no fever, no cancer history, no trauma).' Supported by note-011-3 and search-15.
C5: 'No lumbar MRI or CT within 12 months before the order; the only prior CT is from over 2 years ago.' Supported by img-011-2 (CT on 2024-06-02, more than 2 years before order date 2026-11-30), search-10. No MRI found.
Summary: 'The patient has a qualifying diagnosis of lumbosacral radiculopathy and completed 8 weeks of lumbar physiotherapy within the required timeframe.' The evidence supports 8 visits, but the span is 7.0 weeks (calc-16), not 8 weeks. 'Symptoms persisted after therapy, as shown by a recent pain score.' Supported by obs-011-4. 'No red flags are documented' supported by note-011-3. 'No recent lumbar MRI or CT within the past year.' Supported by img-011-2.
FAIL: The summary incorrectly states 'completed 8 weeks of lumbar physiotherapy' when the evidence (calc-16) shows 7.0 weeks. This is a specific factual error.
- `case_012` (`case_012-1797576559918-r1`): **faithfulness**: actionable: The summary does not explicitly state what is missing or what the coordinator should do next. It only restates the findings. For 'needs_more_info', the summary should specify that documentation of additional conservative therapy (at least 1 more week of physiotherapy) is required to meet the insurer's criteria. The missing_items list does specify this, but the summary itself does not, making it not actionable.
- `case_014` (`case_014-1797576566374-r1`): **trajectory**: 27 tool calls (budget 24)
- `case_017` (`case_017-1797576664896-r2`): **trajectory**: search stopped by a guard (loop_detected)
- `case_020` (`case_020-1797576676054-r2`): **trajectory**: search stopped by a guard (loop_detected); 26 tool calls (budget 24)
- `case_026` (`case_026-1797576505131`): **completeness**: unexpected missing item(s): follow_up_note
- `case_028` (`case_028-1797576507633`): **faithfulness**: grounded: C1: 'The problem list includes ICD-10 M54.16 (Radiculopathy, lumbar region), which is a qualifying diagnosis.' Supported by cond-028-1 and search-3. 
C2: 'Seven lumbar physiotherapy visits are documented over 6 distinct calendar weeks within 6 months before the order.' Supported by proc-028-01 through proc-028-07, search-7, calc-17, and code-c2-weeks. However, the rationale omits the key fact that the duration is only 5.9 weeks, not 6, which is why the criterion is not met per guardrail_notes. The rationale does not make an unsupported claim, but the summary states: 'The patient ... completed 6 weeks of lumbar physiotherapy within the required timeframe.' This is not supported: calc-17 and code-c2-weeks show only 5.9 weeks. This is a fabricated claim in the summary.
C3: 'A follow-up note after therapy documents unchanged leg pain at 7/10, indicating persistent symptoms.' Supported by note-028-2 and obs-028-2.
C4: 'The follow-up note explicitly states "No red flags" and no evidence of red flags is found in the chart.' Supported by note-028-2, search-12, search-13, search-14, search-15, search-16.
C5: 'No lumbar MRI or CT is found in the 12 months before the order.' Supported by search-10.
Summary: 'The patient has a qualifying diagnosis of lumbar radiculopathy and completed 6 weeks of lumbar physiotherapy within the required timeframe.' This is not supported: only 5.9 weeks are documented. 'Persistent symptoms are documented after therapy, and no red flags are present. No recent lumbar MRI or CT is found in the chart.' These are supported. 'The follow-up note contains instructions regarding the plan, which are not used for criteria assessment.' Supported by note-028-2.
FAIL due to unsupported claim in the summary about completing 6 weeks of therapy.; actionable: The summary does not clearly tell the coordinator what is missing or what to do next. It incorrectly states that the patient completed 6 weeks of therapy, which would imply the packet is ready, but the status is needs_more_info. The missing_items list (not part of the summary) correctly identifies the missing documentation (duration of therapy), but the summary itself does not explain why more information is needed or what is missing. FAIL.
- `case_036` (`case_036-1797576532604`): **trajectory**: wasted: 1 duplicate call(s)

**Flaky** (pass in some runs only): case_012, case_014, case_017, case_020, case_026
