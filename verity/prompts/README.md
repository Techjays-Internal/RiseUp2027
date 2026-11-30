# Prompts

Each agent prompt is a folder of Markdown sections plus a `manifest.toml` that sets their order. Code never holds prompt text.

```
prompts/
├── __init__.py          loader (system_prompt, text), lint, version hash
└── assessor/            the security assessor agent
    ├── manifest.toml    section order, technique per section, version
    ├── 01_role.md               role prompting
    ├── 02_objective.md          objective + success criteria
    ├── 03_workflow.md           positive instructions, ordered plan
    ├── 04_evidence_rules.md     positive (Do) + negative (Never) instructions
    ├── 05_guardrails.md         scope, untrusted data / prompt injection, privacy, honesty
    ├── 06_examples.md           few-shot examples (dropped in zero-shot mode)
    ├── 07_weakness_catalog.md   closed label set; {weakness_catalog} is filled from the taxonomy
    ├── 08_output_contract.md    output contract
    └── nudge.md                 sent when the model replies without a tool call

researcher/              the deep-research steps (three separate model calls, not agents)
    ├── plan.md              query planner
    ├── critique.md          what is still missing
    └── extract.md           verbatim passage extractor
```

## Changing a prompt

1. Edit the section file. Keep it static: no dates, run ids or company data. Anything dynamic breaks the cached prefix.
2. If the meaning changed, bump `version` in `manifest.toml`.
3. Check it: `uv run verity prompts lint`, then `uv run verity prompts show` to read the assembled result.
4. Measure it: `uv run python -m evals.run_evals`. Compare with the last results in `evals/results/`. Keep the change only if the numbers hold or improve.

## Modes

`VERITY_PROMPT_MODE=few_shot` (default) or `zero_shot`. Zero-shot drops `06_examples.md`. Running the evals in both modes shows what the examples are worth.

## What the lint checks

- every manifest file exists, and the required headings are present
- every tool and every weakness key is mentioned
- no unresolved `{placeholders}`, and no dates or run ids (they would break caching)
- both positive and negative instructions are present
- the prompt fits in a 16,000-character budget

## What the prompt does not have to do

Some rules are enforced by code, so they hold even if a prompt edit weakens the wording:
- quotes must match a tool result word for word
- evidence must come from an earlier turn
- only the company's own domain can be checked
- the active check needs the owner's yes
- web results can only support "reported" weaknesses
- severity is fixed by the taxonomy
