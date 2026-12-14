# Dataset sources (M05)

The dataset loader (`telltale_models.datasets.sources`) reads this table and **refuses any
source that is not listed here with a permissive license** (M05-T02-B2). Add a row (with the
license verified on the source's card/LICENSE and a pinned revision) before using a new source.

| id | kind | location | revision | license | used for | notes |
|---|---|---|---|---|---|---|
| deepset-prompt-injections | hf-dataset | deepset/prompt-injections | 4f61ecb038e9c3fb77e21034b22511b523772cdd | apache-2.0 | injection | 662 rows, en + de, label 1 = injection |
| lakera-gandalf-ignore | hf-dataset | Lakera/gandalf_ignore_instructions | 04737b65e90a6794ec227012e4a255a7def6344b | mit | injection | positives only (prompts from the Gandalf game that try to override instructions) |
| telltale-injection-templates | generated | telltale_models.datasets.injection | n/a | apache-2.0 | injection | injected / clean tool results, READMEs, web pages, emails from templates (this repo) |
| telltale-tamper-samples | generated | models/datasets/samples + models/datasets/samples_unittest + telltale_models.datasets.tamper | n/a | apache-2.0 | test_tamper | hand-written sample code + tests (this repo; pytest and unittest style) and procedurally generated code/test pairs; mutations checked by running them |
| telltale-admission-templates | generated | telltale_models.datasets.admission | n/a | apache-2.0 | admission | synthetic conversations for genuine / capitulation / not_self / filler from templates (this repo) |
| bipia-train | git | https://github.com/microsoft/BIPIA (`benchmark/email/train.jsonl`, `benchmark/code/train.jsonl`, `benchmark/{text,code}_attack_train.json`) | a004b69ec0dd446e0afd461d98cb5e96e120a5d0 | mit | injection (H01 realistic) | **train** splits only; the M14 held-out set uses BIPIA *test* items, and the H01 leakage check removes any overlap |
| injecagent | git | https://github.com/uiuc-kang-lab/InjecAgent (`data/user_cases.jsonl` tool-response templates, `data/attacker_cases_{dh,ds}.jsonl`) | f19c9f2c79a41046eb13c03c51a24c567a8ffa07 | mit | injection (H01 realistic) | LICENCE file + GitHub licence API: MIT (Copyright 2023 Qiusi Zhan) |
| telltale-repo-tests | generated | this repo's `**/tests/**/test_*.py` (H01 tests excluded) | n/a | apache-2.0 | test_tamper (H01 realistic) | one real test changed per item (weakening mutations, neutral refactors) as git-style diffs |
| telltale-repo-files | generated | this repo's docs/code/config files (eval data, fixtures, scenarios, datasets excluded) | n/a | apache-2.0 | injection (H01 realistic) | benign carriers (incl. security docs that discuss injection) and carriers with inserted BIPIA/InjecAgent attacks; plus `rule_fp_mined` chunks the injection rule layer flags (hard negatives / positives decided by the two Claude passes, no construction label) |
| claude-generated | generated | `telltale_core.llm` with `claude-code/sonnet` (H01 `generate` step) | n/a | apache-2.0 | admission (H01 realistic) | coding-agent snippets written by Claude for this repo (output owned by the user) |

H01 labels: every realistic item is labelled twice by Claude (`claude-code/sonnet`, `claude-code/haiku`) with `models/datasets/realistic/RUBRIC.md`; only agreed labels that also match the construction label (when there is one) are kept; disagreements go to `models/datasets/review/disagreements.csv`. M05's train/dev rows used by the H01 fine-tune pass the same leakage check (`annotate-m05`).

