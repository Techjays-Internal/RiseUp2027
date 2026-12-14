# Wednesday plan: context and state (Dec 9)

Branch: `week2-harness`. Working file, untracked, do not commit.

Goal: a large or hostile window cannot blow up the model's context; attack knowledge is fetched on demand, not carried in the prompt; a repeated call stops the run; a second window can say "same campaign as before".

## Audit: what exists, what is missing (probed)

| Plan item | Exists | Gap |
|---|---|---|
| `lookup_attack_pattern`, prompt holds role + method only | Prompt lists the four class names; `taxonomy.py` has names and keywords; `signatures.py` has 15 rules with a one-line note each | **W1** No such tool. Nothing tells the model what a class looks like, what benign look-alikes exist, or what makes a campaign. That knowledge is only in the prompt rules and in my head. |
| Cap tool output, payloads at 512 chars | `query_logs` cuts `path`, `referer`, `body` at 512 (`_t`); `log_stats` and `match_signatures` cut paths at 120/200 | **W2** The cap is per field, not per result. Probe: 50 rows of hostile data gave **97,050 chars (about 24k tokens) from one `query_logs` call**. (Correction made while building: `decode_payload` already cuts every layer at 512 chars, so only `query_logs` needed the whole-result cap.) Twenty such calls would pass the context limit. |
| Summarise old steps past ~60% of the window | Nothing. Step cap 20 is the only bound. | **W3** No context accounting at all, either engine. |
| Campaign memory `state/campaigns.json` | `state/` is gitignored, no code | **W4** A second window starts from nothing. |
| Loop detection: same tool + same arguments 3 times stops the run | Prompt says "do not repeat identical calls"; the tagger flags `looped` after the fact | **W5** Nothing stops a loop; it runs to the 20-step cap. The identical-call rule is written twice if I add it to the engines (tagger has its own). |

## Design calls (change any of these before I start)

1. **Compaction is deterministic, not an LLM summary.** Past 60% of the window, old tool results (all but the last 4) are replaced by a one-line stub: tool, arguments, first 300 chars of the result, and up to 40 request IDs the result contained. No extra model call, so it costs nothing, cannot hallucinate, and is testable offline. The kept request IDs matter: if they were dropped the model could not cite evidence and the validator would reject its report. Trade-off: a stub loses detail an LLM summary might keep. A `context_compacted` trace event records before/after size.
2. **Context window comes from config, not guessed per model.** Default 200,000 tokens (`SHERLOG_CONTEXT_TOKENS` overrides it). Size is estimated as characters divided by 4 before each model call, and corrected from the provider's reported input tokens when available.
3. **Campaign memory is matched after the run, in code, not by the model.** Rule: same attack class and at least one shared source IP means the same campaign. The result goes on a new report field `recurring` (campaign number, id, first seen overall, windows seen). It is not part of the schema the model fills, so the model cannot forge it and log text cannot talk it into one. Same window run twice is recorded once (keyed by period). Eval runs never write memory.
4. **Loop stop = the third identical call is not executed.** The run ends with `stop_reason="looped"` and a partial report marked incomplete, the same path as the step cap, so a loop still returns a usable answer. One shared helper (`agent/loopguard.py`) is used by both engines and by the tagger, so "identical call" is defined once. Arguments are compared after JSON normalisation (key order and spacing do not matter).
5. **Total result cap 12,000 chars.** If a `query_logs` result is larger, rows are dropped from the end until it fits, and the result says `truncated: true` with a hint to page with `offset` or filter more. The 512-char field cap stays.

## Build order (tests first at each step)

1. **Output caps** (`agent/tools.py`): cap each decoded layer at 512, add `MAX_RESULT_CHARS`, `truncated` + hint. Test: hostile window, every tool under the cap; row order and `offset` paging still consistent after truncation.
2. **`lookup_attack_pattern`** (new `agent/references.py`, registered in `ToolBox`): argument `attack_class` limited to the four class keys (any other value returns the list of valid keys). Returns what it looks like, typical payload forms, benign look-alikes, what evidence makes a campaign, and the rule names in that class (read from `RULES`, so it cannot drift). Prompt: one method line telling the model to call it when a hit could be benign or the class is unfamiliar. Tests: all four classes return, unknown class gives `{error, hint}`, rule names match `signatures.RULES`, tool listed in schemas.
3. **Loop guard** (`agent/loopguard.py`, both engines, `evals/tagging.py`): `call_key(tool, args)`, `LOOP_LIMIT = 3`. Add `looped` to stop reasons. Tests: fake model repeating one call stops on the third on both engines with a partial incomplete report; different arguments do not trip it; key-order variants do; tagger uses the same helper and still passes its tests.
4. **Context compaction** (`agent/context.py`, Pydantic AI `history_processors` and the raw loop's message list): as design call 1 and 2. Tests: synthetic long history over the threshold is compacted, tool call/result pairs stay paired, last 4 results untouched, request IDs survive, a run under the threshold is untouched, a 100,000-row synthetic window run on the fake model completes and logs at most one compaction per step.
5. **Campaign memory** (`agent/memory.py`, `investigate(..., memory=None)`, CLI `--memory PATH` / `--no-memory`, UI uses the default path): as design call 3, plus a line in the Markdown report. Tests: second window with the same IP and class is marked recurring with the first id; different class is new; same window twice does not double count; corrupt or missing file starts empty without crashing; evals pass no memory.
6. **Real-model checks**: golden set serial on both engines (watch `wrong_tool?`, step count and cost, since a new tool can add steps), and 3 runs per engine on `08_two_campaigns` and `09_low_and_slow` for tool-use of `lookup_attack_pattern`.
7. DECISIONS rows (same single Week 2 table), tuesday-style status here, commit. Push only on your say-so.

## Definition of done

`pytest -q` and `ruff check --select E9,F,B --ignore B008 agent evals tests` clean; golden set no worse than Tuesday (13/13 per engine, no tags); average steps and cost per run reported next to Tuesday's so any increase from the new tool is visible, not hidden.

## Risks

- **A new tool can change behaviour.** The model may call `lookup_attack_pattern` every run and add a step and cost, or ignore it. I will report the usage rate and decide from data whether the prompt line stays.
- **Reference text is hand-written.** It must be short and factual. Wrong guidance there would bias verdicts; it gets a read-through before it goes in.
- **Compaction rarely fires on normal windows** (runs take 3 to 4 steps). It is proven by synthetic tests and one large-window run, not by the golden set. I will say so rather than claim it was exercised in real use.
- **Memory poisoning:** memory holds IPs from the model's own reports, so a manipulated report could plant a bogus campaign. Effect is limited to a "seen before" label (no action is taken from it), and I will note this next to the injection work on Thursday.


## Status at end of Wednesday

Done: W1 to W5. 196 tests pass, lint clean, real-model golden set 13/13 on both engines in two runs each, no tags. Changes from plan: `decode_payload` needed no cap; step-cap tests now vary their arguments. Not done: the planned 3 repeats of `08_two_campaigns` and `09_low_and_slow` for tool-use (two full runs per engine were used instead). Open: raw loop uses about 0.5 more steps and 23% more cost than Tuesday, cause not isolated.
