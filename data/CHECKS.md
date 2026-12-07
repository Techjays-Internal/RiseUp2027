# Data checks: banking77

Source: https://github.com/PolyAI-LDN/task-specific-datasets/tree/57ec275d8078af65b7731c2a98be812d844a6d6b/banking_data  
Licence: CC-BY-4.0 (Casanueva et al. 2020, 'Efficient Intent Detection with Dual Sentence Encoders')  
Held-out set: the published test split, unchanged, fixed before any training.

| Check | Result |
|---|---|
| Raw rows (train / test) | 10003 / 3080 |
| Dropped as malformed | {'train': {}, 'test': {}} |
| Duplicates dropped from train | 4 |
| Duplicates inside test (reported, kept) | 1 |
| Train rows dropped for overlapping test | 7 |
| Train texts with conflicting labels | 0 |
| Final train / val / test | 8992 / 1000 / 3080 |
| Rows per label, min-max (train, val, test) | [31, 168], [4, 19], [40, 40] |

File hashes are in `checks.json`; a rerun must reproduce them.
