# Case-file mode (design contract)

Status: built on `feat/case-file-mode` and the default since 2026-12-05 (DECISIONS D15). This file is the
contract the parts were built against.

## Why

In skills mode the model drives a fixed sequence (verify, `load_skill`, `get_order`, `check_policy`,
then a write tool), which costs a model call per step, and the system prompt and tool list change
when a skill loads. In case mode, code does the fixed work: it builds one **case file** for an order
(facts plus every action the policy allows right now) and the model converses and picks from those
options. The prompt and the tool list never change.

Skills mode stays. `AGENT_MODE` chooses: `case` (default) or `skills`.

## Tools in case mode (fixed, five)

| Tool | Args | What it does |
|---|---|---|
| `verify_customer` | unchanged | unchanged |
| `open_case` | `order_id` | Read-only. Returns the case file (below). Fails with the usual P1 errors before verification or for another customer's order. |
| `get_evidence` | `order_id`, `source` | Read-only for the model. Reads one evidence source of a disputed delivery claim and logs the read; a result can lead to further sources. |
| `act` | `order_id`, `action_id`, `new_address?`, `note?` | Carries out one option from the case file. `writes=True`, so the existing P3 confirm gate applies to it: first call prepares, the same call in the next customer turn runs. |
| `escalate` | unchanged | unchanged (P4, no confirm gate) |

`load_skill`, `get_order` and the other per-skill tools are not bound and are refused in case mode.

Claims (disputed "marked delivered, never received" orders that have evidence on file) are the one case whose
options change while the conversation runs: the case file lists the evidence to review, the model reads it with
`get_evidence` and follows the leads, and opening the case again shows the outcomes that evidence allows
(`claims.reship`, `claims.refund`, `claims.review`, which requires `note` as the summary for the reviewer).

## Case file (the `open_case` result)

```json
{
  "ok": true,
  "order": { "...the same fields get_order returns today..." },
  "facts": { "delivery": {...}, "billing": {...} },
  "options": [ { "id": "returns.exchange.defective", "summary": "...", "when": "the item is defective",
                 "rule_ids": ["R4"] } ],
  "not_available": [ "Refund for a change of mind: opened electronics delivered 19 days ago, past the 7-day window (R2)." ],
  "guidance": [ "For a size exchange, put any size the customer mentions in the note." ],
  "note": "Offer only the options listed. Handing over to a person (escalate) is always available."
}
```

`options` come from `Option.public()` (`support_agent/case/model.py`): the internal `tool` and `args`
are never shown to the model.

## Each skill contributes a case module

`support_agent/skills/<name>/case.py` exposes:

```python
def build(s: Session, order: dict) -> SkillCase: ...
```

- `order` is the dict returned by `tools.guards.owned_order` (identity already checked).
- It must be read-only and must reuse the skill's existing `policy.py` functions and read helpers.
  It must not duplicate rule logic.
- It enumerates options across the customer situations the policy distinguishes. Example for returns:
  evaluate each reason (`defective`, `wrong_size`, `changed_mind`) and emit one `Option` per allowed
  (reason, action) pair, with `when` saying which situation it is for; emit a `not_available` line
  for situations where nothing is allowed.
- An `Option` names the existing write tool and its fixed args (without `order_id` and `note`), so
  the existing handler, with all its guards and policy re-checks, is what runs.
- If the order already has a resolution (`guards.existing_resolution`), skills that would close the
  order emit no options.

Option ID convention: `<skill>.<action>[.<qualifier>]`, lowercase, stable.
Examples: `returns.exchange.defective`, `returns.refund.changed_mind`, `delivery.investigate.delayed`,
`cancel_modify.cancel`, `cancel_modify.change_address` (requires `new_address`),
`billing.refund_duplicate`, `billing.investigate_payment`.

The builder finds case modules by importing `support_agent.skills.<name>.case` for every registered
skill; a skill without one contributes nothing.

## `act`

1. `owned_order` (P1).
2. Rebuild the options for the order now (nothing is trusted from the earlier call).
3. Unknown `action_id`: error listing the valid IDs.
4. Missing required input (e.g. `new_address`): error naming it.
5. Build the underlying tool's args: `{order_id, **option.args, note, new_address?}`, validate them with
   that tool's Pydantic model, call its handler directly (the gate already ran on `act`).
6. Return the handler's result plus `action_id`.

## What does not change

Guards (P1, P2, one resolution per order), `record_action` as the only writer, action names and
statuses in the `actions` table (so eval `outcome` checks are unchanged), tracing, the checkpointer.

## File ownership while this is built

| Area | Files |
|---|---|
| Core | `support_agent/case/builder.py`, `support_agent/case/tools.py`, `support_agent/tools/registry.py`, `support_agent/tools/session.py`, `support_agent/tools/__init__.py`, `support_agent/config.py`, `support_agent/agents/langgraph_agent.py`, `support_agent/agents/prompts.py`, `.env.example`, `tests/test_case_core.py`, `tests/test_case_agent.py` |
| Skill case modules | `support_agent/skills/*/case.py` (new), `tests/test_case_options.py` |
| Writes and policy data | `support_agent/store/*.py`, `support_agent/tools/guards.py`, `support_agent/skills/*/tools.py`, `support_agent/skills/*/policy.py`, `support_agent/policy_values.py` + data file, `docs/policies/*.md`, `tests/test_writes.py`, `tests/test_policy_values.py` |
| Contract (do not edit) | `support_agent/case/model.py`, `support_agent/case/__init__.py`, this file |
