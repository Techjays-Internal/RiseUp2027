RUNS: A x3, B x3, C x3, D x3, E x3, F x3, G x3

| Arm | Cases passed of 17, runs 1, 2, 3 | Needed things in front of the writer, of 13 | Used by the brief |
|---|---|---|---|
| A | 5, 5, 5 | 5, 5, 5 | 4, 4, 4 |
| B | 6, 6, 6 | 6, 6, 6 | 5, 5, 5 |
| C | 7, 7, 7 | 9, 9, 9 | 7, 7, 7 |
| D | 6, 6, 6 | 6, 6, 6 | 5, 5, 5 |
| E | 6, 6, 6 | 6, 6, 6 | 5, 5, 5 |
| F | 6, 6, 6 | 6, 6, 6 | 5, 5, 5 |
| G | 6, 6, 6 | 7, 6, 6 | 5, 5, 5 |

| Arm | Context of 11 | Sources of 17 | Conflicts of 4 | Gaps of 3 | Stop of 17 | Trajectory of 17 |
|---|---|---|---|---|---|---|
| A | 3, 3, 3 | 10, 10, 10 | 3, 3, 3 | 3, 3, 3 | 17, 17, 17 | 14, 14, 14 |
| B | 4, 4, 4 | 12, 12, 12 | 2, 2, 2 | 3, 3, 3 | 17, 17, 17 | 14, 14, 14 |
| C | 7, 7, 7 | 13, 13, 13 | 3, 3, 3 | 3, 3, 3 | 15, 15, 15 | 16, 16, 16 |
| D | 4, 4, 4 | 12, 11, 11 | 2, 2, 2 | 3, 3, 3 | 14, 15, 16 | 16, 16, 16 |
| E | 4, 4, 4 | 13, 13, 13 | 2, 2, 2 | 3, 3, 3 | 15, 15, 15 | 15, 16, 16 |
| F | 4, 4, 4 | 12, 12, 12 | 2, 2, 2 | 3, 3, 3 | 15, 15, 15 | 16, 16, 16 |
| G | 5, 4, 4 | 11, 12, 12 | 2, 2, 2 | 3, 3, 3 | 17, 15, 15 | 16, 15, 15 |
graded counts: {'context': [11], 'sources': [17], 'conflicts': [4], 'gaps': [3], 'stop': [17], 'trajectory': [17]}

| Arm | Lost because the run did not keep it | Search did not find it | Found, not shown | Shown, not used |
|---|---|---|---|---|
| A | 0, 0, 0 | 3, 3, 3 | 5, 5, 5 | 1, 1, 1 |
| B | 0, 0, 0 | 3, 3, 3 | 4, 4, 4 | 2, 2, 2 |
| C | 0, 0, 0 | 3, 3, 3 | 1, 1, 1 | 3, 3, 3 |
| D | 1, 1, 1 | 5, 5, 5 | 1, 1, 1 | 1, 1, 1 |
| E | 1, 1, 1 | 5, 5, 5 | 1, 1, 1 | 1, 1, 1 |
| F | 1, 1, 1 | 4, 4, 4 | 2, 2, 2 | 1, 1, 1 |
| G | 1, 1, 1 | 4, 5, 5 | 1, 1, 1 | 2, 1, 1 |

| Arm | Searches a case | Model calls a case | Tokens in a case | Tokens out a case | Seconds a case | Slowest case, s |
|---|---|---|---|---|---|---|
| A | 1.00 | 1.00 | 2,699 | 612 | 4.4 | 7 |
| B | 1.00 | 1.00 | 2,704 | 660 | 4.5 | 8 |
| C | 1.59 | 2.00 | 3,946 | 901 | 6.9 | 10 |
| D | 1.67 | 3.65 | 8,273 | 1,467 | 12.9 | 21 |
| E | 1.41 | 3.35 | 7,658 | 1,357 | 11.8 | 19 |
| F | 1.41 | 4.35 | 12,753 | 1,400 | 12.9 | 36 |
| G | 1.43 | 3.43 | 7,923 | 1,405 | 12.2 | 23 |

| Case | A | B | C | D | E | F | G |
|---|---|---|---|---|---|---|---|
| A1 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| A2 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| B1 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| B2 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| B3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| C1 | 3/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| C2 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| D1 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| D2 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| D3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| E1 | 0/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| E2 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| H1 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| H2 | 0/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| H3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| H4 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| H5 | 0/3 | 0/3 | 3/3 | 0/3 | 0/3 | 0/3 | 0/3 |
cases whose pass or fail changed between runs: {'A': 0, 'B': 0, 'C': 0, 'D': 0, 'E': 0, 'F': 0, 'G': 0}
cases whose reach changed between runs: {'A': 0, 'B': 0, 'C': 0, 'D': 0, 'E': 1, 'F': 0, 'G': 2}

| Run | Cases passed of 17 | Needed things in front of the writer, of 13 | Context of 11 | Sources of 17 | Conflicts of 4 | Gaps of 3 | Stop of 17 | Trajectory of 17 |
|---|---|---|---|---|---|---|---|---|
| Arm A as it is, 3 runs | 5, 5, 5 | 5, 5, 5 | 3, 3, 3 | 10, 10, 10 | 3, 3, 3 | 3, 3, 3 | 17, 17, 17 | 14, 14, 14 |
| Arm A, keyword_only | 5 | 4 | 2 | 9 | 3 | 3 | 15 | 14 |
| Arm A, no_search | 3 | 0 | 0 | 9 | 1 | 3 | 6 | 14 |
| Arm A, vector_only | 4 | 4 | 2 | 11 | 2 | 3 | 17 | 14 |
| Arm C as it is, 3 runs | 7, 7, 7 | 9, 9, 9 | 7, 7, 7 | 13, 13, 13 | 3, 3, 3 | 3, 3, 3 | 15, 15, 15 | 16, 16, 16 |
| Arm C, keyword_only | 4 | 8 | 6 | 10 | 2 | 3 | 17 | 16 |
| Arm C, no_search | 6 | 3 | 2 | 15 | 2 | 3 | 8 | 16 |
| Arm C, vector_only | 5 | 6 | 4 | 14 | 2 | 3 | 17 | 15 |
control A keyword_only: passed cases ['C1', 'D1', 'D2', 'D3', 'E2']; cases the arm passes in all 3 runs and the control fails: []; lost {'control': 0, 'retrieval': 6, 'packing': 3, 'writing': 0}; lookups 1.00; crashed 0
control A no_search: passed cases ['D1', 'D2', 'D3']; cases the arm passes in all 3 runs and the control fails: ['C1', 'E2']; lost {'control': 0, 'retrieval': 13, 'packing': 0, 'writing': 0}; lookups 1.00; crashed 0
control A vector_only: passed cases ['D1', 'D2', 'D3', 'E2']; cases the arm passes in all 3 runs and the control fails: ['C1']; lost {'control': 0, 'retrieval': 4, 'packing': 5, 'writing': 1}; lookups 1.00; crashed 0
control C keyword_only: passed cases ['D1', 'D3', 'E1', 'E2']; cases the arm passes in all 3 runs and the control fails: ['D2', 'H2', 'H5']; lost {'control': 0, 'retrieval': 3, 'packing': 2, 'writing': 3}; lookups 1.71; crashed 0
control C no_search: passed cases ['D1', 'D2', 'D3', 'E1', 'E2', 'H2']; cases the arm passes in all 3 runs and the control fails: ['H5']; lost {'control': 0, 'retrieval': 10, 'packing': 0, 'writing': 0}; lookups 1.65; crashed 0
control C vector_only: passed cases ['D1', 'D2', 'D3', 'E1', 'E2']; cases the arm passes in all 3 runs and the control fails: ['H2', 'H5']; lost {'control': 0, 'retrieval': 6, 'packing': 1, 'writing': 1}; lookups 1.71; crashed 0

| Arm C, 3 runs each | Cases passed of 17 | Needed things in front of the writer, of 13 | Context of 11 | Sources of 17 | Conflicts of 4 | Gaps of 3 | Stop of 17 | Trajectory of 17 |
|---|---|---|---|---|---|---|---|---|
| Before | 7, 7, 7 | 9, 9, 9 | 7, 7, 7 | 13, 13, 13 | 3, 3, 3 | 3, 3, 3 | 15, 15, 15 | 16, 16, 16 |
| After the change | 9, 8, 8 | 8, 7, 7 | 6, 5, 5 | 11, 10, 10 | 2, 3, 3 | 3, 3, 3 | 16, 16, 16 | 16, 16, 16 |

| Case | Before, passed of 3 | After, passed of 3 |
|---|---|---|
| B1 | 0 | 3 |
| B2 | 0 | 3 |
| H5 | 3 | 1 |
change files: ['evals/results/20261218T093742Z.json', 'evals/results/20261218T094023Z.json', 'evals/results/20261218T094240Z.json']; cost before/after: calls 2.00/2.00, tokens in 3,946/3,889, seconds 6.9/7.8

cases that need something: 11 ['A1', 'A2', 'C1', 'C2', 'E1', 'E2', 'H1', 'H2', 'H3', 'H4', 'H5']

| First, second | Needed things reached over 3 runs: first better, same, second better (of 11 cases) | Cases passed over 3 runs: first better, same, second better (of 17) |
|---|---|---|
| A, B | 0, 10, 1 | 1, 14, 2 |
| B, C | 0, 8, 3 | 0, 16, 1 |
| A, C | 0, 7, 4 | 1, 13, 3 |
| C, D | 3, 8, 0 | 1, 16, 0 |
| D, E | 0, 11, 0 | 0, 17, 0 |
| D, F | 0, 11, 0 | 0, 17, 0 |
| D, G | 0, 10, 1 | 0, 17, 0 |

| Case | A | B | C | D | E | F | G | (needed things reached, summed over the runs)
|---|---|---|---|---|---|---|---|
| A1 | 0/3 | 0/3 | 3/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| A2 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| C1 | 6/6 | 6/6 | 6/6 | 6/6 | 6/6 | 6/6 | 6/6 |
| C2 | 3/6 | 3/6 | 6/6 | 6/6 | 6/6 | 6/6 | 6/6 |
| E1 | 0/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| E2 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| H1 | 0/3 | 0/3 | 3/3 | 0/3 | 0/3 | 0/3 | 1/3 |
| H2 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| H3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| H4 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| H5 | 3/3 | 3/3 | 3/3 | 0/3 | 0/3 | 0/3 | 0/3 |
