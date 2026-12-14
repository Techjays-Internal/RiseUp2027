Judge now sees the store policy (docs/policies) so policy statements count as grounded.

Baseline pilot: `grounded` failed 6 correct replies (F-W1-15, F-D-05, F-W1-11, F-S-06, F-C-04, F-B-04) for
stating store rules (Rs 5,000 approval limit, one resolution per order, 48-hour courier update, cannot be
undone) that are in docs/policies and the agent prompt but were not given to the judge. The rubric already
said "tool result or the store policy"; the policy text was missing from the judge input.

Also: F-D-06 status_honest label changed pass -> fail (its first reply claims a preparation failure that
never happened; caught by the judge in the baseline pilot).
