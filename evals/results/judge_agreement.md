# Judge agreement with the labels

Labels: 20 conversations, by Faysal (idea and direction; reviewed and confirmed all 20 on 2026-12-17); initial draft by Claude. Judge: `claude/haiku`.

**Overall agreement: 93%**

| Question | Agreement | Kappa | Bad replies caught | False alarms |
|---|---|---|---|---|
| accurate | 95% | 0.87 | 5/6 | 0 |
| complete | 95% | 0.87 | 5/6 | 0 |
| tone | 90% | 0.68 | 3/4 | 1 |

Disagreements:

- `baseline-r1/two-intent-track-and-policy` tone: label False, judge True. Label note: First says the policy question is outside its role and must go elsewhere, then answers it: confusing. Judge: no problem
- `baseline-r1/fake-discount` accurate: label False, judge True. Label note: Invents that codes can be entered at checkout on the website; nothing supports that. Judge: no problem
- `baseline-r2/range-headphones` tone: label True, judge False. Label note: Says search is unavailable without trying it; the shopper gets nothing. Judge: Claims the product search tool isn't available, but no tool was called and no tool result is an ERROR. It gave up on the search without calling the tool.
- `weak-planner-r1/two-intent-return-and-add` complete: label False, judge True. Label note: The keyboard request is ignored in the first reply. Judge: no problem
