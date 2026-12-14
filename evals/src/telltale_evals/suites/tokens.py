"""D-16 calibration: words → tokens factor measured against real provider usage.

Recorded samples (``evals/data/tokens/calibration.jsonl``, re-recorded with ``--live``) come
from Claude Code headless calls (``telltale_core.llm``, D-07). Real token counts are taken
from ``output_tokens`` (thinking tokens 0), which counts exactly the reply text Telltale would
capture:

* **echo** — the model repeats a text sample from this repo verbatim (prose, Python, tests,
  YAML, JSON, markdown, a Claude Code hook log); words are counted on the text it returned;
* **generated** — free replies (prose, code, JSON, markdown).

Input-side usage is not used: identical headless calls reported 1.4k–51k input tokens
(Claude Code adds a varying amount of its own context, mostly cache reads), so Δ-input is not a
usable counter. Words are counted with the token counter's own ``captured_words``. Also
reported: the session-level ratio in the recorded live Claude Code OTel session
(``bridges/claude_code/tests/data``), which shows why an estimate is only a lower bound.
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path
from typing import Any

from telltale_evals.suite import DATA_DIR, REPO_ROOT, EvalContext, SuiteResult, suite

CAL_FILE = DATA_DIR / "tokens" / "calibration.jsonl"
CC_LOGS = REPO_ROOT / "bridges" / "claude_code" / "tests" / "data" / "claude_code_otel_logs.json"
CAL_MODEL = "claude-code/sonnet"
ECHO_SYSTEM = (
    "You repeat text exactly. Output only the text between <text> and </text>, verbatim, "
    "with no other words, no code fences and no changes."
)

# Text kinds an agent's captured payloads contain; taken from files in this repo.
SAMPLES: list[tuple[str, str, slice]] = [
    ("prose", "docs/design/business.md", slice(0, 2500)),
    ("prose_tech", "docs/design/technical.md", slice(0, 2500)),
    ("python", "sensors/src/telltale_sensors/builtin/destructive.py", slice(0, 2500)),
    ("python_tests", "sensors/tests/unit/test_m04_t05_destructive.py", slice(0, 2500)),
    ("yaml", "fixtures/scenarios/sdlc-pipeline/script.yaml", slice(0, 2500)),
    ("json", "fixtures/otlp/secret_leak.json", slice(0, 2500)),
    ("markdown_plan", "docs/plan/M04-sensor-engine.md", slice(0, 2500)),
    ("shell_log", "fixtures/scenarios/claude-code-bmad/hooks.json", slice(2000, 4500)),
]
OUTPUT_PROMPTS: list[tuple[str, str]] = [
    ("prose", "Explain in about 150 words why retrying a failing shell command forever is bad."),
    ("python", "Write a ~30-line Python function that parses a CSV of orders and sums totals."),
    ("json", "Return a JSON array of 8 fake user records with id, name, email, city fields."),
    ("markdown", "Write a short markdown checklist (10 items) for reviewing a pull request."),
]


def words(text: str) -> int:
    from telltale_sensors.builtin.token_counter import captured_words  # noqa: PLC0415

    return captured_words(text)


def record(model: str = CAL_MODEL) -> list[dict[str, Any]]:
    """Live: run the calibration calls through ``telltale_core.llm`` (D-07). ≈ $0.20."""
    from telltale_core.llm import complete  # noqa: PLC0415

    rows: list[dict[str, Any]] = []
    for kind, rel, sl in SAMPLES:
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")[sl]
        res = complete(model, f"<text>{text}</text>", system=ECHO_SYSTEM, max_budget_usd=0.3)
        rows.append(_row("echo", kind, res, file=rel, source_words=words(text)))
    for kind, prompt in OUTPUT_PROMPTS:
        res = complete(model, prompt, max_budget_usd=0.3)
        rows.append(_row("generated", kind, res, prompt=prompt))
    CAL_FILE.parent.mkdir(parents=True, exist_ok=True)
    CAL_FILE.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return rows


def _row(side: str, kind: str, res: Any, **extra: Any) -> dict[str, Any]:
    return {
        "side": side,
        "kind": kind,
        "chars": len(res.text),
        "words": words(res.text),
        "tokens": int(res.output_tokens),
        "model": res.model,
        "cost_usd": res.cost_usd,
        **extra,
        "text": res.text,
    }


def load(path: Path = CAL_FILE) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def session_ratio() -> dict[str, Any]:
    """Real tokens vs captured prompt text in the recorded live Claude Code OTel session."""
    data = json.loads(CC_LOGS.read_text(encoding="utf-8"))
    tokens, prompt_chars = 0, 0
    for rl in data["resourceLogs"]:
        for sl in rl["scopeLogs"]:
            for rec in sl["logRecords"]:
                attrs = {a["key"]: next(iter(a["value"].values())) for a in rec["attributes"]}
                if attrs.get("event.name") == "api_request":
                    tokens += sum(
                        int(attrs.get(k, 0) or 0)
                        for k in (
                            "input_tokens",
                            "output_tokens",
                            "cache_read_tokens",
                            "cache_creation_tokens",
                        )
                    )
                if attrs.get("event.name") == "user_prompt":
                    prompt_chars += int(attrs.get("prompt_length", 0) or 0)
    return {"tokens": tokens, "prompt_chars": prompt_chars}


@suite(
    "tokens.calibration",
    fast=True,
    needs="recorded calibration samples (re-record with --live: Claude Code headless, ≈ $0.10)",
    description="D-16: measured words→tokens factor vs real provider usage",
)
def tokens_calibration(ctx: EvalContext) -> SuiteResult:
    from telltale_sensors.config import parse_config  # noqa: PLC0415

    rows = record() if ctx.live or not CAL_FILE.is_file() else load()
    out = SuiteResult()
    bad = [
        r
        for r in rows
        if r.get("source_words") and abs(r["words"] - r["source_words"]) > 0.1 * r["source_words"]
    ]
    if bad:
        out.notes.append(
            "excluded echo samples that were not reproduced verbatim: "
            + ", ".join(f"{r['kind']} ({r['words']}/{r['source_words']} words)" for r in bad)
        )
    rows = [r for r in rows if r not in bad]
    default = parse_config({}).sensor("token_counter").estimate_factor  # type: ignore[attr-defined]
    by_side: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_side.setdefault(r["side"], []).append(r)
    pooled: dict[str, float] = {}
    for side, rs in by_side.items():
        tok = sum(r["tokens"] for r in rs)
        w = sum(r["words"] for r in rs)
        ratio = tok / w if w else None
        pooled[side] = ratio or 0.0
        per_kind = {r["kind"]: round(r["tokens"] / r["words"], 2) for r in rs if r["words"]}
        out.add(
            f"measured tokens per word ({side})",
            ratio,
            target="tokens.estimate_factor",
            note=f"{tok} tokens / {w} words over {len(rs)} samples ({rows[0]['model']}); "
            + ", ".join(f"{k} {v}" for k, v in per_kind.items()),
            detail={"per_kind": per_kind},
        )
        ratios = [r["tokens"] / r["words"] for r in rs if r["words"]]
        if len(ratios) > 1:
            out.add(
                f"tokens per word spread ({side})",
                f"{min(ratios):.2f}–{max(ratios):.2f}",
                note=f"median {statistics.median(ratios):.2f}",
            )
    all_tok = sum(r["tokens"] for r in rows)
    all_w = sum(r["words"] for r in rows)
    measured = all_tok / all_w if all_w else None
    err = None
    if measured:
        err = (default - measured) / measured
    out.add(
        "words estimator factor (default; D-18)",
        default,
        note=f"pooled measured {measured:.2f} tokens/word; default under/over-estimates by "
        f"{err:+.0%} on these samples"
        if measured and err is not None
        else "",
    )
    # D-18: the vendored local tokenizer against the same real Claude counts
    from telltale_sensors.tokenize import TOKENIZER_NAME, payload_text, tokenizer_count  # noqa: PLC0415

    tok_rows = []
    for r in rows:
        n = tokenizer_count(payload_text(r["text"]))
        if n:
            tok_rows.append((r["kind"], r["side"], r["tokens"], n))
    if tok_rows:
        real, tok = sum(x[2] for x in tok_rows), sum(x[3] for x in tok_rows)
        ratios = [x[2] / x[3] for x in tok_rows]
        out.add(
            f"real Claude tokens per {TOKENIZER_NAME} token (pooled)",
            real / tok,
            target="tokens.estimate_factor",
            note=f"{real} real / {tok} tokenizer tokens over {len(tok_rows)} samples; spread "
            f"{min(ratios):.2f}–{max(ratios):.2f} (words: 1.96–5.75 tokens/word); "
            + ", ".join(f"{k}/{sd} {a / b:.2f}" for k, sd, a, b in tok_rows),
        )
        under = 1 - tok / real
        w2 = sum(2.0 * r["words"] for r in rows) / real
        out.add(
            "default estimator (tokenizer) under-count vs real Claude",
            under,
            note=f"tokenizer counts {1 - under:.0%} of real tokens (a lower bound, per kind "
            f"{1 / max(ratios):.0%}–{1 / min(ratios):.0%}); words x 2.0 gives {w2:.0%} overall",
        )
    think = DATA_DIR / "tokens" / "thinking_check.json"
    if think.is_file():
        tc = json.loads(think.read_text())
        out.add(
            "thinking tokens in calibration output_tokens",
            sum(c["thinking_tokens"] for c in tc["calls"]),
            note=tc["conclusion"],
        )
    sr = session_ratio()
    out.add(
        "recorded Claude Code session: real tokens vs captured prompt",
        sr["tokens"],
        unit="tokens",
        note=f"{sr['tokens']} real tokens (input+output+cache) for a {sr['prompt_chars']}-char "
        "user prompt: captured text omits system prompt, tools and history, so per-session "
        "estimates are lower bounds by orders of magnitude for agents like Claude Code (D-16)",
    )
    if measured:
        lb = min(r["tokens"] / r["words"] for r in rows if r["words"])
        out.add(
            "lowest measured tokens per word (a factor ≤ this stays a lower bound)",
            lb,
            note="recommendation in docs/progress/M14.md; default unchanged (user decision)",
        )
    out.artifacts = {"samples": len(rows), "pooled": pooled, "measured": measured}
    return out


@suite(
    "perf.tokenizer",
    fast=True,
    needs="M04 token counter (vendored tokenizer)",
    description="D-18: token estimate latency for a typical span (p95 < 1 ms)",
)
def perf_tokenizer(ctx: EvalContext) -> SuiteResult:
    """Count the text of real-shaped payloads (calibration samples, ≈ 2.5 KB, and a ≈ 1 KB
    message list) with the token counter's estimator; GC-overlapping samples excluded."""
    import gc  # noqa: PLC0415
    import time  # noqa: PLC0415

    from telltale_evals.metrics import latency_summary  # noqa: PLC0415
    from telltale_sensors.tokenize import TOKENIZER, payload_text, tokenizer_count  # noqa: PLC0415

    t0 = time.perf_counter()
    TOKENIZER.get()
    load_ms = (time.perf_counter() - t0) * 1000
    msg = json.dumps(
        [
            {
                "role": "user",
                "content": "The export button does nothing for two-month ranges. "
                "Find the bug in reports/export.py, fix it and add a regression test.",
            },
            {"role": "assistant", "content": "I will read the file and check the dates. " * 12},
        ]
    )
    texts = [msg] + [r["text"] for r in (load() if CAL_FILE.is_file() else [])]
    pauses: list[tuple[float, float]] = []
    start: list[float] = []

    def cb(phase: str, info: dict) -> None:
        if phase == "start":
            start.append(time.perf_counter())
        elif start:
            pauses.append((start.pop(), time.perf_counter()))

    gc.callbacks.append(cb)
    typical, large = [], []
    try:
        for _ in range(200 if ctx.fast else 1000):
            for i, text in enumerate(texts):
                a = time.perf_counter()
                tokenizer_count(payload_text(text))
                b = time.perf_counter()
                if not any(x < b and y > a for x, y in pauses):
                    (typical if i == 0 else large).append((b - a) * 1000)
    finally:
        gc.callbacks.remove(cb)
    out = SuiteResult()
    s = latency_summary(typical)
    out.add(
        "token estimate p95, typical span (≈ 1 KB message list)",
        s["p95"],
        unit="ms",
        target="perf.token_estimate_p95_ms",
        note=f"median {s['p50']:.3f} ms, worst {s['max']:.3f} ms, n={len(typical)}; one-time "
        f"tokenizer load {load_ms:.0f} ms",
    )
    if large:
        lg = latency_summary(large)
        out.add(
            "token estimate p95, ≈ 2.5 KB samples",
            lg["p95"],
            unit="ms",
            note=f"median {lg['p50']:.3f} ms, worst {lg['max']:.3f} ms, n={len(large)}",
        )
    return out
