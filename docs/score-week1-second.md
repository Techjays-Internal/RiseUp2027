# Week 1 score

- Cases passed: 6 of 11
- Recall: 5 of 5 planted bugs
- Proven tests: 19; wrong ones (fail with bugs off, or match no planted bug): 2
- Hunt time: 1263 s; estimated API-price cost: $5.91

| case | persona | bugs on | result | note |
| --- | --- | --- | --- | --- |
| w1-bug-1 | keyboard-kai | 1 | PASS | found 1 |
| w1-bug-2 | keyboard-kai | 2 | PASS | found 2 |
| w1-bug-5 | fuzzer-fox | 5 | FAIL | opened pages outside the front page |
| w1-bug-7 | fuzzer-fox | 7 | FAIL | missed 7; 1 false alarm(s) |
| w1-bug-8 | fuzzer-fox | 8 | FAIL | opened pages outside the front page |
| w1-clean-1 | keyboard-kai | none | FAIL | 1 false alarm(s) |
| w1-clean-2 | fuzzer-fox | none | PASS | nothing proven, as expected |
| w1-both-kai | keyboard-kai | 1,2 | PASS | found 1,2 |
| w1-all-fox | fuzzer-fox | 5,7,8 | PASS | found 5,7,8 |
| w1-pair-5-8 | fuzzer-fox | 5,8 | FAIL | opened pages outside the front page |
| w1-pair-7-8 | fuzzer-fox | 7,8 | PASS | found 7,8 |
