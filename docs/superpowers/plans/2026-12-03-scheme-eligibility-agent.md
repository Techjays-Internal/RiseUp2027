# Scheme Eligibility Agent Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A LangGraph chat agent that turns a citizen's description into a list of central government schemes they are eligible for, with reasons, documents and apply links.

**Architecture:** Eligibility lives as structured rules in `data/schemes.json`; a deterministic rule engine (`rules.py`) decides eligible / maybe / not_eligible per scheme. A LangGraph graph wraps it: an LLM extracts profile facts, the engine matches, the graph either asks the one most valuable question or has the LLM write the answer from engine output only.

**Tech Stack:** Python 3.11, LangGraph, langchain-anthropic, pydantic v2, python-dotenv, rich, pytest.

**Spec:** `docs/superpowers/specs/2026-12-03-scheme-eligibility-agent-design.md`

## Global Constraints

- No real personal data anywhere: personas are invented; nothing is persisted.
- Scheme data is public; every scheme carries `source_url` to an official page.
- Anthropic key from `.env` (`ANTHROPIC_API_KEY`) or an `ant auth login` profile, model from `ANTHROPIC_MODEL` (default `claude-opus-5-5`). `.env` is git-ignored.
- Rule engine and data tests run with no network and no key. LLM tests skip when the key is absent.
- Answer prompt may only use matcher output; it must not add schemes, amounts or URLs.
- Every answer ends with the fixed caveat: "Eligibility shown here is indicative. Please confirm with the scheme office or the official website before applying."

## Review Focus

1. A profile with every field `null` must yield no `not_eligible` and all schemes `maybe`, never a crash. Test in Task 2.
2. A rule referencing a field that is not on `Profile` must fail data validation, not silently pass. Test in Task 3.
3. A user who answers "I don't know" must leave the field `null`, not set a default. Test in Task 5 (stub LLM returns no change).
4. The `decide` node must stop asking after 4 ask turns even if `maybe` schemes remain. Test in Task 5.
5. An `any_of` group with one unknown and one failing rule is `maybe`, not `not_eligible`. Test in Task 2.

---

### Task 1: Scaffold

**Files:** Create `requirements.txt`, `.env.example`, `.gitignore`, `scheme_agent/__init__.py`, `tests/__init__.py`, `pytest.ini`.

- [ ] `git init`; write `.gitignore` (`.env`, `.venv/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`).
- [ ] `requirements.txt`: `langgraph>=0.2`, `langchain-anthropic>=0.2`, `langchain-core>=0.3`, `pydantic>=2`, `python-dotenv`, `rich`, `pytest`.
- [ ] `.env.example` with `OPENAI_API_KEY=` and `ANTHROPIC_MODEL=claude-opus-5-5`.
- [ ] Create venv, install requirements; `pytest` runs and reports 0 tests.
- [ ] Commit `chore: scaffold project`.

### Task 2: Rule engine

**Files:** Create `scheme_agent/state.py`, `scheme_agent/rules.py`; Test `tests/test_rules.py`.

**Produces:**
- `state.py`: `class Profile(BaseModel)` with the 19 optional fields from the spec (all default `None`); `class Rule(BaseModel)`: `field: str, op: Literal["eq","in","lte","gte","between","is_true"], value: Any, note: str = ""`; `class Scheme(BaseModel)`: `id, name, ministry, category, summary, benefit, eligibility: list[Rule], any_of: list[list[Rule]] = [], required_documents: list[str], apply_url, source_url`.
- `rules.py`: `class MatchResult(BaseModel)`: `scheme_id, status: Literal["eligible","maybe","not_eligible"], passed: list[str], failed: list[str], unknown_fields: list[str]`; `evaluate_rule(rule: Rule, profile: Profile) -> Literal["pass","fail","unknown"]`; `evaluate_scheme(scheme: Scheme, profile: Profile) -> MatchResult`; `match_all(schemes: list[Scheme], profile: Profile) -> list[MatchResult]` sorted eligible, maybe, not_eligible.

- [ ] Write failing tests: `test_eq_pass`, `test_lte_fail`, `test_between_pass`, `test_unknown_field_is_unknown`, `test_all_pass_is_eligible`, `test_one_fail_is_not_eligible`, `test_one_unknown_no_fail_is_maybe_and_lists_field`, `test_empty_profile_all_maybe`, `test_any_of_one_pass_is_pass`, `test_any_of_unknown_and_fail_is_unknown`, `test_match_all_sorted`.
- [ ] Run `pytest tests/test_rules.py -v`; expect ImportError failures.
- [ ] Implement `state.py` and `rules.py`. Semantics: a scheme is `not_eligible` if any rule (or any `any_of` group) fails; `maybe` if none fail and at least one is unknown; else `eligible`. An `any_of` group passes if any rule passes, fails only if all fail, otherwise unknown.
- [ ] Run tests; expect all PASS. Commit `feat: rule engine`.

### Task 3: Scheme data

**Files:** Create `data/schemes.json`, `scheme_agent/data.py`; Test `tests/test_data.py`.

**Produces:** `load_schemes(path: Path | None = None) -> list[Scheme]`; `validate_schemes(schemes) -> list[str]` returning problems (unknown profile field in a rule, missing source_url, duplicate id).

- [ ] Write failing tests: `test_loads_at_least_25_schemes`, `test_all_rule_fields_exist_on_profile`, `test_every_scheme_has_source_url_and_apply_url`, `test_ids_unique`, `test_validate_rejects_unknown_field` (constructs a bad scheme inline).
- [ ] Run; expect failures.
- [ ] Write `data/schemes.json`: 25 to 30 central schemes across the 10 categories (PM-KISAN, PMJAY, PMAY-G, PMAY-U, Sukanya Samriddhi, APY, PM Mudra, PM SVANidhi, PM Ujjwala, MGNREGA, NSP pre/post-matric SC/OBC, PM Vishwakarma, PMJJBY, PMSBY, PM Matru Vandana, Stand-Up India, PM Kisan Maandhan, IGNOAPS, IGNWPS, Indira Gandhi Disability Pension, PM Fasal Bima, KCC, PMEGP, PM-YASASVI, National Means-cum-Merit Scholarship, PMKVY, PM Surya Ghar, Ayushman Vay Vandana, PM Jan Dhan). Rules use only Profile fields. Benefit text is a plain statement; official source URLs on `.gov.in` domains.
- [ ] Implement `data.py`. Run tests; expect PASS. Commit `feat: scheme dataset and loader`.

### Task 4: Personas and offline check

**Files:** Create `data/personas.json`, `scheme_agent/personas.py`; Test `tests/test_personas_offline.py`.

**Produces:** `class Persona(BaseModel)`: `name, story: str, profile: Profile, expected_eligible: list[str]`; `load_personas() -> list[Persona]`; `check_persona_offline(persona, schemes) -> tuple[set[str], set[str]]` returning (missing, unexpected) eligible ids.

- [ ] Write failing test `test_every_persona_matches_expected_offline` (asserts missing and unexpected are empty for each persona) and `test_at_least_8_personas`.
- [ ] Write 8 to 10 personas: a small farmer in Tamil Nadu, a street vendor in Delhi, a girl-child's parent, a pregnant woman below poverty line, a senior citizen widow, an SC student, an unemployed graduate wanting a business, a person with disability, a construction worker without a bank account, an artisan. `story` is first-person prose used as the chat opener. `profile` is fully specified. `expected_eligible` is hand-authored, then confirmed by the test.
- [ ] Implement `personas.py`. Run; PASS. Commit `feat: demo personas`.

### Task 5: LangGraph agent

**Files:** Create `scheme_agent/prompts.py`, `scheme_agent/graph.py`; Test `tests/test_graph.py`.

**Consumes:** `Profile`, `Scheme`, `match_all`, `load_schemes`.

**Produces:**
- `class AgentState(TypedDict)`: `messages: Annotated[list[BaseMessage], add_messages]`, `profile: Profile`, `results: list[MatchResult]`, `ask_turns: int`, `done: bool`.
- `class ProfileUpdate(BaseModel)`: same fields as `Profile`, all optional; used as structured output of extract. Only non-None fields overwrite.
- `build_graph(llm: BaseChatModel, schemes: list[Scheme]) -> CompiledGraph`. Nodes `extract`, `match`, `decide` (conditional edge to `ask` or `answer`), `ask`, `answer`. `ask` and `answer` end the turn.
- `decide` rule: go to `ask` if `ask_turns < 4` and there is at least one `maybe` scheme whose `unknown_fields` has length 1 or 2; else `answer`.
- `prompts.py`: `EXTRACT_SYSTEM`, `ASK_SYSTEM`, `ANSWER_SYSTEM`, `CAVEAT` (the exact sentence from Global Constraints). `ANSWER_SYSTEM` says: use only the provided matcher output; list eligible schemes with benefit, documents, apply link; list maybe schemes with what to confirm; no other schemes, amounts or URLs; end with CAVEAT.
- `make_llm() -> BaseChatModel` reading env (`ChatAnthropic(model=ANTHROPIC_MODEL, max_tokens=4096)`, structured output via `method="json_schema"`).

- [ ] Write failing tests using a stub chat model (a minimal `BaseChatModel` subclass whose `with_structured_output` returns a canned `ProfileUpdate` and whose `invoke` returns canned text): `test_extract_merges_only_non_null`, `test_unknown_answer_leaves_field_null`, `test_decide_asks_when_one_field_missing`, `test_decide_answers_after_4_ask_turns`, `test_answer_ends_with_caveat`.
- [ ] Run; expect failures.
- [ ] Implement `prompts.py` and `graph.py`. Pass the stub via `build_graph(llm, schemes)`; structured output via `llm.with_structured_output(ProfileUpdate)`.
- [ ] Run; PASS. Commit `feat: langgraph agent`.

### Task 6: CLI

**Files:** Create `scheme_agent/cli.py`, `scheme_agent/__main__.py`; Test `tests/test_cli_live.py` (skipped without key).

**Produces:** `python -m scheme_agent chat`, `python -m scheme_agent persona <name>`, `python -m scheme_agent check`.

- [ ] `chat`: rich-formatted loop; keeps one `AgentState` across turns; `exit` quits.
- [ ] `persona <name>`: sends `story` as the first message, auto-answers ask turns from the persona's `profile` by feeding "Here are the details: <json of asked fields>", prints final answer.
- [ ] `check`: runs every persona through the live graph, compares eligible ids in `results` to `expected_eligible`, prints a table and exits non-zero on any mismatch.
- [ ] Live test `test_persona_farmer_live` marked `skipif(not OPENAI_API_KEY)`.
- [ ] Run `python -m scheme_agent check` with the key; all personas pass. Commit `feat: cli`.

### Task 7: Docs and write-up

**Files:** Create `README.md`, `docs/writeup-week1.md`.

- [ ] README: what it is, setup (venv, `.env`), the three commands, a 3-minute demo script (persona run, then a live chat with a new story), the three-week plan, data sources note.
- [ ] `docs/writeup-week1.md`: header line plus the six template sections filled from the actual build and test output.
- [ ] Commit `docs: readme and week 1 write-up`.
