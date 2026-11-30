# Week 1 score

- Cases passed: 11 of 11
- Recall: 5 of 5 planted bugs
- Proven tests: 18; wrong ones (fail with bugs off, or match no planted bug): 0
- Hunt time: 1136 s; estimated API-price cost: $5.25

| case | persona | bugs on | result | note |
| --- | --- | --- | --- | --- |
| w1-bug-1 | keyboard-kai | 1 | PASS | found 1 |
| w1-bug-2 | keyboard-kai | 2 | PASS | found 2 |
| w1-bug-5 | fuzzer-fox | 5 | PASS | found 5 |
| w1-bug-7 | fuzzer-fox | 7 | PASS | found 7 |
| w1-bug-8 | fuzzer-fox | 8 | PASS | found 8 |
| w1-clean-1 | keyboard-kai | none | PASS | nothing proven, as expected |
| w1-clean-2 | fuzzer-fox | none | PASS | nothing proven, as expected |
| w1-both-kai | keyboard-kai | 1,2 | PASS | found 1,2 |
| w1-all-fox | fuzzer-fox | 5,7,8 | PASS | found 5,7,8 |
| w1-pair-5-8 | fuzzer-fox | 5,8 | PASS | found 5,8 |
| w1-pair-7-8 | fuzzer-fox | 7,8 | PASS | found 7,8 |
