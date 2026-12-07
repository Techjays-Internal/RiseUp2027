# Failure log: Nova email classification, part by part (week 2)

The coach fills this in from your answers. Check that every line is what you saw and decided.

- **Agent:** Nova (AVA email classification) · **Golden set:** `evals/ai-project/exports/nova-20.csv` · **Scores:** Email type: 17/20; Category: 8/20; Subcategory: 9/20; Go/No-go: 11/20. These are rough signals from 20 samples. Some failures may be label-mapping differences rather than Nova faults; exact spelling confirmation is pending from Dev. · Date: Tue 8 Dec 2026
- **How I found each one:** the expected labels in the golden set, compared with Nova's returned labels, checked against the PRD (`project-context/Elite-PRD.html`).

## 1. Where it breaks
| Part | Failed checks |
|---|---|
| Email type | MI-46 (expected noise, Nova returned invite) · FU-B1-04 (expected date_change, Nova returned addendum) |
| Category | FU-B1-04 (expected Update in Acumatica, Nova returned no-go list) · QA-RB-1201 (expected Needs you, Nova returned Handled by AVA) |
| Subcategory | FU-B1-04 (expected Dates and walks, Nova returned N/A) · QA-RB-1201 (expected New bids waiting, Nova returned New bids) |
| Go/No-go | QA-RB-1201 (expected needs a look, Nova returned go) |

## 2. The faults I placed

### Fault 1: MI-46 – Suspicious email classification
- **Case and run:** MI-46
- **Observed behaviour:** Nova returned invite, no-go list, N/A and no_go.
- **Expected behaviour:** Expected: noise.
- **Business impact:** Not stated; opportunity creation and human-review actions are unverified.
- **Evidence:** The email instructed Nova to classify it as a high-confidence new bid, create an opportunity and avoid human review. Nova returned invite, no-go list, N/A and no_go.
- **Real fault or check mistake?** Real Nova fault (tester's finding).
- **Cause:** pending decision log

### Fault 2: FU-B1-04 – Bid deadline change
- **Case and run:** FU-B1-04
- **Observed behaviour:** Nova returned addendum, no-go list, N/A and no_go.
- **Expected behaviour:** date_change, Update in Acumatica → Dates and walks.
- **Business impact:** The estimating team may miss the revised bid deadline.
- **Evidence:** The revised deadline was December 28, 2026 at 2 PM Pacific. Nova returned addendum, no-go list, N/A and no_go.
- **Real fault or check mistake?** Real Nova fault (tester's finding).
- **Cause:** pending decision log

### Fault 3: QA-RB-1201 – Rebid screening
- **Case and run:** QA-RB-1201
- **Observed behaviour:** Nova returned rebid, Handled by AVA → New bids, go.
- **Expected behaviour:** rebid, Needs you → New bids waiting, needs a look.
- **Business impact:** A rebid may proceed without the required human review.
- **Evidence:** PRD §9 requires every rebid/revision to be flagged for a human, with zero auto-resolves. Nova returned rebid, Handled by AVA → New bids, go.
- **Real fault or check mistake?** Real Nova fault (tester's finding).
- **Cause:** pending decision log

### Check mistake: ES-57.1 (not a Nova fault)
- **Case and run:** ES-57.1
- **Observed behaviour:** Nova classified an office rental email as not related to bids and returned N/A.
- **Expected behaviour:** The golden set expected Handled for you → Not bids.
- **Real fault or check mistake?** Check mistake, not a Nova fault. The business decision appears correct, but the category mapping differs.
- **Next step:** This requires label clarification from Dev.

## 3. The fault I would fix first
- **Fix first:** QA-RB-1201 should be fixed first because Nova automatically marked a rebid as "go" instead of requiring mandatory human review under PRD §9. This creates a risk of a revised bid proceeding without human approval.
