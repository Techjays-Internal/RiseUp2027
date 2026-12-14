"""A per-step trace of one text-mode run: one JSON object per line.

    tracer = Tracer(None)                  # traces/<run_id>.jsonl (git-ignored)
    tracer.step("model_call", model="gemini-3.5-flash-lite", latency_ms=412.0, tokens={...})
    tracer.step("tool_call", name="log_water", args={"ml": 250})
    tracer.step("tool_result", name="log_water", latency_ms=1.3, result_summary="...")
    tracer.step("final", text="...")

Every line has ts, run_id, step (1, 2, ...), kind, latency_ms and tokens ({"prompt", "output",
"total"} from the model's usage data, or null when there is none, as with the offline planner),
plus the fields the caller passes.

A trace holds the steps, the tool arguments and results, tokens, cost and time. The words
typed and replied (the "user" and "text" fields) are left out, as their length in characters,
unless FORKCAST_LOG_TRANSCRIPTS=1 or the caller passes keep_text=True (the golden set does: its
conversations are synthetic). It never holds the user id (a bearer credential) or an API key.
"""

import json
import os
import secrets
import sys
from pathlib import Path

from forkcast.clock import Clock, SystemClock

KINDS = ("model_call", "tool_call", "tool_result", "final", "summary")
WORDS = ("user", "text")  # the fields that hold what someone typed or was told
TRACE_DIR = "traces"


class Tracer:
    def __init__(
        self,
        path: str | None,
        run_id: str | None = None,
        *,
        clock: Clock | None = None,
        keep_text: bool | None = None,
    ):
        self.clock = clock or SystemClock()
        if keep_text is None:
            keep_text = os.environ.get("FORKCAST_LOG_TRANSCRIPTS", "").strip() == "1"
        self.keep_text = keep_text
        self.run_id = run_id or f"{self.clock.now():%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
        self._stderr = path == "-"
        self.path = None if self._stderr else Path(path or f"{TRACE_DIR}/{self.run_id}.jsonl")
        self._step = 0
        self._records: list[dict] = []

    @property
    def display(self) -> str:
        """Where the trace goes, for printing."""
        return "stderr" if self.path is None else self.path.as_posix()

    def step(self, kind: str, **fields) -> dict:
        if kind not in KINDS:
            raise ValueError(f"trace kind must be one of {', '.join(KINDS)}, not {kind!r}")
        self._step += 1
        latency = fields.pop("latency_ms", None)
        if not self.keep_text:
            for k in WORDS:
                if isinstance(fields.get(k), str):
                    fields[f"{k}_chars"] = len(fields.pop(k))
        record = {
            "ts": self.clock.now().isoformat(timespec="milliseconds"),
            "run_id": self.run_id,
            "step": self._step,
            "kind": kind,
            "latency_ms": None if latency is None else round(float(latency), 1),
            "tokens": fields.pop("tokens", None),
            **fields,
        }
        line = json.dumps(record, ensure_ascii=False, default=str)
        if self.path is None:
            print(line, file=sys.stderr, flush=True)
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        self._records.append(record)
        return record

    def summary(self) -> dict:
        """Write and return the run's totals: model and tool calls, tokens, cost and time.

        tokens is null when no model call reported any; cost_usd is null when any model call was
        unpriced (an unknown model), so a total is never an undercount. latency_ms adds up the
        turns' wall times.
        """
        calls = [r for r in self._records if r["kind"] == "model_call"]
        reported = [r["tokens"] for r in calls if r.get("tokens")]
        tokens = None
        if reported:
            tokens = {k: sum(t.get(k) or 0 for t in reported) for k in ("prompt", "output", "total")}
        costs = [r.get("cost_usd") for r in calls]
        cost = None if any(c is None for c in costs) else round(sum(c or 0.0 for c in costs), 6)
        finals = [r["latency_ms"] or 0 for r in self._records if r["kind"] == "final"]
        return self.step(
            "summary",
            latency_ms=sum(finals),
            tokens=tokens,
            model_calls=len(calls),
            tool_calls=sum(1 for r in self._records if r["kind"] == "tool_call"),
            cost_usd=cost,
        )


def modality_tokens(usage) -> dict | None:
    """{"in": {"text": n, "audio": n, "video": n, ...}, "out": {...}} from a usage report's
    per-modality details, or None when the API sent none."""
    if usage is None:
        return None

    def counts(details) -> dict:
        out: dict[str, int] = {}
        for d in details or []:
            modality = getattr(getattr(d, "modality", None), "value", None) or str(getattr(d, "modality", ""))
            out[modality.lower()] = out.get(modality.lower(), 0) + (getattr(d, "token_count", None) or 0)
        return out

    got = {
        "in": counts(getattr(usage, "prompt_tokens_details", None)),
        "out": counts(getattr(usage, "candidates_tokens_details", None)),
    }
    return got if got["in"] or got["out"] else None


def tokens_from_usage(usage) -> dict | None:
    """{"prompt", "output", "total"} from a Gemini usage_metadata, or None when there is none.

    Output includes thinking tokens: Google bills them at the output rate.
    """
    if usage is None:
        return None
    answer = getattr(usage, "candidates_token_count", None)
    thoughts = getattr(usage, "thoughts_token_count", None)
    output = None if answer is None and thoughts is None else (answer or 0) + (thoughts or 0)
    return {
        "prompt": getattr(usage, "prompt_token_count", None),
        "output": output,
        "total": getattr(usage, "total_token_count", None),
    }


def format_call(name: str, args: dict) -> str:
    """log_water(ml=250): a tool call as a grader reads it."""
    shown = ", ".join(f"{k}={json.dumps(v, ensure_ascii=False, default=str)}" for k, v in args.items())
    return f"{name}({shown})"


def _range(r: dict, low: str = "kcal_low", high: str = "kcal_high") -> str:
    return f"{r.get(low)}–{r.get(high)} kcal"


def _lookup_item(item: dict) -> str:
    head = f"{item.get('food')} {item.get('grams', 0):g} g → "
    if item.get("source") == "fooddata_central":
        return head + f'FoodData Central "{item.get("matched_name")}" {_range(item)}'
    return head + f"no database match, model estimate {_range(item)}"


def summarize_result(name: str, result: dict) -> str:
    """One line saying what a tool did, with the numbers it returned."""
    if not isinstance(result, dict):
        return str(result)[:160]
    if result.get("error"):
        return f"error: {result['error']}"
    if name == "lookup_nutrition":
        items = "; ".join(_lookup_item(i) for i in result.get("items", []))
        plate = _range(result, "plate_kcal_low", "plate_kcal_high")
        return f"plate {plate} ({result.get('confidence')} confidence): {items}"
    if name == "log_meal":
        if result.get("duplicate"):
            return f"already logged as meal {result.get('meal_id')} ({_range(result)})"
        return f"saved meal {result.get('meal_id')}: {_range(result)} ({result.get('confidence')} confidence)"
    if name == "update_meal":
        return f"updated meal {result.get('meal_id')}: {_range(result)}"
    if name == "log_water":
        return f"water today {result.get('total_today_ml')} of {result.get('goal_ml')} ml"
    if name == "get_today_summary":
        labels = ", ".join(m.get("label", "?") for m in result.get("meals", [])) or "none"
        water = f"water {result.get('water_ml')} of {result.get('water_goal_ml')} ml"
        return f"meals: {labels}; {_range(result)}; {water}"
    if name == "remember":
        return f"remembered (memory_id {result.get('memory_id')})"
    if name == "forget":
        return "forgotten"
    if name == "update_profile":
        profile = result.get("profile") or {}
        shown = ", ".join(f"{k}: {profile[k]}" for k in ("name", "diet", "allergies") if profile.get(k))
        return f"profile saved ({shown})" if shown else "profile saved"
    return json.dumps(result, ensure_ascii=False, default=str)[:160]
