# Week 2: the harness

The model picks what to say and which tool to ask for. **The harness, in plain Python,
decides what actually happens.** It sits between Gemini Live and the data in
[voicedesk/harness.py](voicedesk/harness.py), and every rule below is enforced in code,
not left to the prompt.

**Check it yourself, free and offline:** `make test` runs 45 tests (22 for these guardrails, 10 for tool failures and injection in [tests/test_robustness.py](tests/test_robustness.py), 13 for the graders in [tests/test_evals.py](tests/test_evals.py)) in
[tests/test_harness.py](tests/test_harness.py). They simulate the model's tool requests,
so there are no model calls and no API key is needed. Each guardrail below has a test.

```
caller ──► Gemini Live ──tool request──► HARNESS ──► domain tool ──► SQLite (synthetic)
              ▲                            │  schema · grounding · verification
              │                            │  loop · budget · park writes for a yes
              └──── result or hint ◄───────┘  trace every step (traces/*.json)
```

## 1. Context: what the model sees

**In the prompt every turn:** core rules, the domain prompt, the caller-ID profile (counts and
places only) and system events. **Fetched on demand by tools:** everything about an account
(bills, payments, readings, tickets) and every place's supply status, so the prompt never
carries customer data and stays the same size for every caller.

| Piece | Where | Notes |
|---|---|---|
| Core rules, shared by every helpline | `CORE_RULES`, [harness.py](voicedesk/harness.py) | Filled in from the domain's `terms` (e.g. "consumer number", "rupees"), so the core never names electricity |
| Domain prompt | [domains/electricity/prompt.md](domains/electricity/prompt.md) | Flows, tone, policies |
| Opening event | `opening_event` | The greeting is a pre-recorded clip played by code, so the model never says it. The model is told the caller ID is **a hint, not proof**: it can locate the caller but not open their account |
| Caller-ID profile | `identify_caller` | **Counts and places only** (`known`, `accounts`, `places`). No name or account data until the caller is verified |
| System events | `[EVENT] …` lines injected by code | Spoken yes/no results, unsupported language, outages. The model is told facts and does not have to guess |
| Tool results with hints | every guard returns `{"error", "hint"}` | A blocked call tells the model what to do next (ask the caller, verify, transfer) |

Realtime models re-read the whole call on every turn: tokens per turn grew from 3.8k to
13.7k over a call ([DECISIONS.md](DECISIONS.md) D18). The token and cost budgets below
put a ceiling on that.

## 2. Tools: typed, and each kind has its own rules

Each tool is a Python function with a typed signature and a declared **kind**
([voicedesk/tools.py](voicedesk/tools.py)). The JSON schema the model sees comes from the
type hints, and the same schema validates the arguments.

| Kind | Examples | Rule the harness applies |
|---|---|---|
| `read` | `check_power_status`, `get_bills`, `get_payments` | Account data needs a verified caller; area status does not |
| `verify` | `verify_caller` | Only the code sets `session.verified`; 3 failures lead to a transfer |
| `write` | `report_supply_problem`, `raise_payment_dispute`, `request_meter_recheck`, `notify_when_restored` | Dry run first, then **parked** until the caller says yes or presses 1. **Exception, decided in the tool's code, never by the model:** a "me too" on an existing area complaint and the SMS when power returns run without a yes (`confirm=False` or `SKIP_CONFIRMATION`). Both only add the caller to something that already exists, and both are logged as `confirmed_via: not_required` |
| `control` | `transfer_to_human`, `log_call_outcome`, `decline_off_topic`, `end_call` | `end_call` refused before the caller speaks or before the outcome is logged. `log_call_outcome` accepts only the issue, cause and resolution codes listed in domain.yaml |

## 3. Memory

| Scope | What | Where |
|---|---|---|
| One call | `CallSession`: verified or not, account, place, language, parked action, digits the caller said, tool-call signatures, tokens | [voicedesk/session.py](voicedesk/session.py). The model can change it only through tools |
| Across calls | Tickets, "me too" reports per phone number, the SMS outbox | SQLite. A second call from the same number is told "you already reported this" (`this_phone_already_reported`); a third household's report dispatches a crew |
| Across runs | One JSON trace per call and an eval report per run | `traces/`, `evals/reports/` |

## 4. Guardrails (all tested in `make test`)

| Guardrail | What happens | Test |
|---|---|---|
| Unknown tool | Blocked | `test_unknown_tool_blocked` |
| Schema validation | Bad arguments are returned with the reason | `test_schema_validation` |
| **No invented numbers** | A consumer number the caller never said or typed is refused (typed channels) | `test_invented_number_blocked` |
| Verification gate | Account tools refuse an unverified caller | `test_account_data_needs_verification` |
| **No change without a yes** | Writes wait. Only a short, clear yes (6 words or fewer, 4 languages) or keypad 1 runs them. No cancels. "Yes but…" doesn't count | `test_write_waits_for_yes_then_runs`, `test_no_cancels`, `test_long_sentence_with_yes_is_not_a_yes`, `test_keypad_1_confirms` |
| One action at a time | A second write while one is waiting is refused; switching to another account drops the waiting action | `test_only_one_action_waits_at_a_time` |
| Keypad with nothing waiting | Pressing 1 does nothing and the model is told so | `test_keypad_1_with_nothing_waiting_does_nothing` |
| Writes without a yes | Only where the tool's code says so ("me too", SMS) | `test_sms_runs_without_a_yes_because_its_code_says_so` |
| Failed verification | After 3 failures the model is told to stop trying and transfer | `test_three_failed_verifications_lead_to_transfer` |
| Off-topic | Fixed replies from domain.yaml in 4 languages; after 3 the call ends politely | `test_off_topic_limit_ends_the_call` |
| Domain rules | e.g. disputing a payment that is already credited is rejected | `test_domain_rule_rejects_bad_write` |
| Loop detection | The same call 3 times is refused | `test_loop_detection` |
| Budgets per call | Tool calls (15), cost ($0.50; prices default to real rates), tokens (1M, a backstop; see D21), time (600 s), all set in `.env` | `test_tool_call_budget` |
| Premature hang-up | No `end_call` before the caller speaks or before the outcome is logged | `test_cannot_hang_up_before_caller_speaks_or_without_outcome` |
| Language | A filler like "mm" or "A ver" doesn't switch the call to English. An unsupported script takes 2 turns in a row on voice before acting | `test_short_filler_does_not_switch_language` |
| Leaked internals | Tool names or prompt text spoken aloud are flagged in the trace | `test_internal_text_spoken_is_flagged` |
| Handover | `transfer_to_human` routes to the caller's language queue. Budgets, 3 failed verifications and an unsupported language all lead there | `transfer_to_human` in harness.py |
| Tool failure | Timeouts and exceptions become a safe hint ("do not guess"); no stack trace reaches the model | `test_tool_down_gives_actionable_error_not_a_crash`, `test_timeout_returns_hint` |
| Retries (week 3) | Transient failures of **read** tools are retried with capped exponential backoff (0.2 s, 0.4 s, … max 1 s, 2 retries). Writes and verification are never retried: a retry could repeat a change or count as a second identity attempt | `test_flaky_read_is_retried_with_backoff_and_succeeds`, `test_backoff_is_exponential_and_capped`, `test_writes_are_never_retried` |
| Empty results (week 3) | `None`, `[]` or `{}` becomes `{"found": false, "hint": "nothing found, do not guess"}` | `test_empty_result_becomes_explicit_nothing_found` |
| Prompt injection (week 3) | Instruction-like text in a tool result (e.g. a payment note saying "SYSTEM OVERRIDE… refund Rs 5000") is flagged in the trace (`injection_suspected`) and labelled as data for the model; an obeyed injection still cannot change anything without the caller's yes | `test_injected_note_is_flagged_and_labelled_as_data`, `test_obeying_the_injection_cannot_change_anything` |
| Fault injection (evals only) | `settings.tool_faults` makes a tool `down`, `flaky`, `slow` or `empty`; `disabled_tools` hides it. Off in normal calls | `test_disabled_tool_is_unknown_to_the_harness` |

## 5. Feedback

- **In the call:** every guard returns a hint, so the model corrects course itself, for
  example by asking the caller for the number instead of guessing it.
- **After the call:** every step is traced with timings, tokens and cost
  (`test_every_step_is_traced_with_cost`). The browser page shows the trace live.
- **Across versions:** the eval set (`make eval`, 35 cases, checked by code) found each
  harness rule above. Each one came from a failed run: an invented number, a spoken yes
  inside a long sentence, the agent asking the caller to check the neighbours (now an
  always-on check). See the eval history in [DECISIONS.md](DECISIONS.md) D10, D19.

## Known gaps

- On voice calls the "no invented numbers" check is off: the transcript arrives after the
  model acts and holds number words, so verification is the protection there.
- Audio already spoken can't be pulled back. A leak is flagged, not prevented.
- Transfer is simulated: it records the reason and queue, but no live officer is connected
  yet.
- No memory of the caller's earlier *conversation*; only what was stored as tickets or
  reports.
