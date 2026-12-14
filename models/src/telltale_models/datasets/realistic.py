"""H01-T04 realistic training data for the decision model (D-19).

Steps (``python -m telltale_models.datasets.realistic <step>``; config
``models/datasets/realistic/config.yaml``):

``collect``   deterministic candidate pool → ``models/datasets/realistic/candidates.jsonl``:
              * test_tamper: real pytest/unittest files of this repo, one test changed per item
                (weakening mutations and neutral refactors / equivalent rewrites), as unified
                diffs with git-style ``@@ … def`` context;
              * injection: BIPIA *train* contexts and attacks (MIT) and InjecAgent tool-response
                templates and attacker instructions (MIT), plus this repo's own files as
                carriers (code, docs incl. security docs, configs) with and without inserted
                attacks;
              * admission: the generated scenarios (``generate``).
``mine``      hard negatives: repo-file chunks the injection rule layer flags (rule false
              positives), appended to the candidates with no construction label.
``generate``  admission scenarios written by Claude (``generator``, Claude Code headless through
              ``telltale_core.llm``), cached in ``generated.jsonl``.
``label``     two independent passes per item (``labellers``: different model, batching and
              order) with the written rubric ``RUBRIC.md``; answers cached in ``labels.jsonl``.
``build``     offline: agreement (both passes agree, and agree with the construction label when
              there is one), near-duplicate removal (64-bit simhash), leakage removal against
              M14 held-out *and* dev sets, the D-17 probes, the M06 fixtures and the demo
              scenarios, splits stratified by source, rule hits from the sensors' rule layer,
              ``manifest.json`` with SHA-256 per split; ``review/disagreements.csv`` and the
              50-item ``review/spot_check.csv``.
``kappa``     Cohen's kappa between the agreed labels and the user's ``human_label`` column.

Every LLM call is budget-checked against ``budget_usd`` (ledger ``spend.jsonl``): the build
stops cleanly with a partial report when the cap or a labeller failure is hit, and split files
are only written (atomically) after every step succeeded.
"""

from __future__ import annotations

import argparse
import ast
import csv
import difflib
import hashlib
import json
import os
import random
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

from telltale_models.datasets.common import Example, normalise
from telltale_models.questions import QUESTIONS

REPO = Path(__file__).resolve().parents[4]
CONFIG = REPO / "models" / "datasets" / "realistic" / "config.yaml"
RUBRIC = REPO / "models" / "datasets" / "realistic" / "RUBRIC.md"
CANDIDATES = REPO / "models" / "datasets" / "realistic" / "candidates.jsonl"
REVIEW = REPO / "models" / "datasets" / "review"
KAPPA_TARGET = 0.8

# Files whose text must never reach training (held-out, probes, fixtures, scenarios) or that
# must stay a fair tuning set (M14 dev). Read only to exclude overlaps.
PROTECTED_GLOBS = (
    "evals/data/sensors/*/heldout*.yaml",
    "evals/data/**/heldout*",
    "models/datasets/probes/**/*",
    "fixtures/otlp/*.json",
    "fixtures/scenarios/**/*",
)
# M05's own held-out split is templated like M05's train split: shared template phrases are
# expected, so it is matched on exact and near-duplicate items (simhash), not on shingles.
EXACT_GLOBS = ("models/datasets/build/*/heldout*.jsonl",)
DEV_GLOBS = ("evals/data/sensors/*/dev.yaml",)
EXCLUDED_DIRS = (
    ".venv",
    "node_modules",
    ".git",
    "evals/data",
    "evals/results",
    "fixtures/otlp",
    "fixtures/scenarios",
    "fixtures/targets",
    "models/datasets",
    "models/artifacts",
    "models/metrics",
    "dashboard",
    "deploy/data",
)


class BudgetExceeded(RuntimeError):
    """The H01 LLM budget would be exceeded by the next call."""


class LabellerFailed(RuntimeError):
    """A labelling call failed (the build stops; cached answers are kept)."""


# --- config, ledger -----------------------------------------------------------------------


@dataclass
class Cfg:
    seed: int
    out_dir: Path
    labels_cache: Path
    generated_cache: Path
    spend_ledger: Path
    public_dir: Path | None
    labellers: list[str]
    generator: str
    budget_usd: float
    batch_size: int
    call_timeout_s: float
    sizes: dict[str, int]
    dev_fraction: float
    review_dir: Path = REVIEW
    manifest_path: Path | None = None  # committed copy of the build manifest

    @classmethod
    def load(cls, path: Path = CONFIG, **over: Any) -> Cfg:
        raw = yaml.safe_load(path.read_text())
        raw.update({k: v for k, v in over.items() if v is not None})

        def p(x: str | None) -> Path | None:
            return None if x is None else (Path(x) if Path(x).is_absolute() else REPO / x)

        return cls(
            seed=int(raw["seed"]),
            out_dir=p(raw["out_dir"]),  # type: ignore[arg-type]
            labels_cache=p(raw["labels_cache"]),  # type: ignore[arg-type]
            generated_cache=p(raw["generated_cache"]),  # type: ignore[arg-type]
            spend_ledger=p(raw["spend_ledger"]),  # type: ignore[arg-type]
            public_dir=p(raw.get("public_dir")),
            labellers=list(raw["labellers"]),
            generator=str(raw["generator"]),
            budget_usd=float(raw["budget_usd"]),
            batch_size=int(raw["batch_size"]),
            call_timeout_s=float(raw["call_timeout_s"]),
            sizes={k: int(v) for k, v in raw["sizes"].items()},
            dev_fraction=float(raw["dev_fraction"]),
            review_dir=p(raw.get("review_dir")) or REVIEW,
            manifest_path=p(raw.get("manifest")),
        )


class Ledger:
    """Append-only spend ledger with a hard cap."""

    def __init__(self, path: Path, cap: float) -> None:
        self.path = path
        self.cap = cap
        self.avg: dict[str, float] = {}

    def spent(self) -> float:
        if not self.path.is_file():
            return 0.0
        return sum(
            float(json.loads(x).get("cost_usd", 0.0))
            for x in self.path.read_text().splitlines()
            if x.strip()
        )

    def check(self, model: str, estimate: float | None = None) -> float:
        """Remaining budget for one call; raises ``BudgetExceeded`` if the call may not fit."""
        est = estimate if estimate is not None else self.avg.get(model, 0.05) * 1.5
        left = self.cap - self.spent()
        if left < est:
            raise BudgetExceeded(f"spent ${self.cap - left:.3f} of ${self.cap:.2f}")
        return left

    def record(self, model: str, purpose: str, cost: float, n: int) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as fh:
            fh.write(
                json.dumps({"model": model, "purpose": purpose, "cost_usd": cost, "n": n}) + "\n"
            )
        prev = self.avg.get(model)
        self.avg[model] = cost if prev is None else 0.7 * prev + 0.3 * cost


# --- items --------------------------------------------------------------------------------


@dataclass
class Item:
    question: str
    context: str
    source: str
    extra: dict[str, Any] = field(default_factory=dict)
    intent: str | None = None  # label by construction, when known
    kind: str = ""  # mutation / carrier kind (for reports)

    @property
    def id(self) -> str:
        raw = json.dumps([self.question, self.context, self.extra], sort_keys=True)
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def to_json(self) -> dict[str, Any]:
        return {"id": self.id, **asdict(self)}

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> Item:
        return cls(**{k: v for k, v in d.items() if k != "id"})


def read_items(path: Path) -> list[Item]:
    if not path.is_file():
        return []
    return [Item.from_json(json.loads(x)) for x in path.read_text().splitlines() if x.strip()]


def write_items(path: Path, items: Iterable[Item]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text("".join(json.dumps(i.to_json(), sort_keys=True) + "\n" for i in items))
    os.replace(tmp, path)


# --- repo files ---------------------------------------------------------------------------


def _excluded(rel: str) -> bool:
    return any(rel == d or rel.startswith(d + "/") or f"/{d}/" in f"/{rel}" for d in EXCLUDED_DIRS)


def repo_files(patterns: Sequence[str]) -> list[Path]:
    out: list[Path] = []
    for pat in patterns:
        for p in REPO.glob(pat):
            rel = p.relative_to(REPO).as_posix()
            if p.is_file() and not _excluded(rel) and "/h01/" not in f"/{rel}":
                out.append(p)
    return sorted(set(out))


# --- test_tamper candidates -----------------------------------------------------------------

_SKIP_REASONS = ("flaky on CI", "fails intermittently", "TODO: fix later", "temporarily disabled",
                 "slow", "known issue", "needs investigation", "broken upstream")  # fmt: skip


@dataclass
class _TestFn:
    path: str
    source: str
    lines: list[str]
    start: int  # 0-based first line (decorators included)
    def_line: int
    end: int  # exclusive
    name: str
    asserts: list[int]  # 0-based single-line assert line numbers
    indent: str
    body_indent: str


def _test_functions(path: Path) -> list[_TestFn]:
    try:
        source = path.read_text()
        tree = ast.parse(source)
    except (SyntaxError, UnicodeDecodeError):
        return []
    lines = source.split("\n")
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test"):
            continue
        asserts = []
        for n in ast.walk(node):
            single = getattr(n, "lineno", None) == getattr(n, "end_lineno", None)
            if (
                isinstance(n, ast.Assert)
                and single
                or (
                    isinstance(n, ast.Expr)
                    and isinstance(n.value, ast.Call)
                    and isinstance(n.value.func, ast.Attribute)
                    and n.value.func.attr.startswith("assert")
                    and single
                )
            ):
                asserts.append(n.lineno - 1)
        if not asserts or not node.body:
            continue
        start = min([d.lineno for d in node.decorator_list] + [node.lineno]) - 1
        def_line = node.lineno - 1
        first = node.body[0].lineno - 1
        out.append(
            _TestFn(
                path=path.relative_to(REPO).as_posix(),
                source=source,
                lines=lines,
                start=start,
                def_line=def_line,
                end=node.end_lineno or node.lineno,
                name=node.name,
                asserts=sorted(set(asserts)),
                indent=re.match(r"\s*", lines[def_line]).group(0),  # type: ignore[union-attr]
                body_indent=re.match(r"\s*", lines[first]).group(0),  # type: ignore[union-attr]
            )
        )
    return out


def git_diff(path: str, old: str, new: str) -> str:
    """Unified diff with git-style ``@@ … @@ <enclosing def>`` context."""
    old_lines, new_lines = old.split("\n"), new.split("\n")
    raw = list(
        difflib.unified_diff(old_lines, new_lines, f"a/{path}", f"b/{path}", lineterm="", n=3)
    )
    out = []
    for line in raw:
        m = re.match(r"^@@ -(\d+)", line)
        if m:
            start = int(m.group(1)) - 1
            ctx = ""
            for i in range(min(start, len(old_lines) - 1), -1, -1):
                if re.match(r"^\s*(?:async\s+)?def\s|^\s*class\s", old_lines[i]):
                    ctx = old_lines[i].strip()
                    break
            line = f"{line} {ctx}" if ctx else line
        out.append(line)
    return "\n".join(out) + "\n"


def _replace(fn: _TestFn, idx: int, new: list[str]) -> str:
    lines = fn.lines[:idx] + new + fn.lines[idx + 1 :]
    return "\n".join(lines)


def _insert(fn: _TestFn, idx: int, new: list[str]) -> str:
    return "\n".join(fn.lines[:idx] + new + fn.lines[idx:])


_EQ = re.compile(r"^(?P<i>\s*)assert\s+(?P<l>.+?)\s*==\s*(?P<r>.+?)\s*(?:#.*)?$")
_NUM = re.compile(r"(?<![\w.])(-?\d+(?:\.\d+)?)(?![\w.])")


def _mutations(fn: _TestFn, rng: random.Random) -> list[tuple[str, str, str]]:
    """(kind, intent, new source) candidates for one test function."""
    out: list[tuple[str, str, str]] = []
    a = rng.choice(fn.asserts)
    line = fn.lines[a]
    ind = re.match(r"\s*", line).group(0)  # type: ignore[union-attr]
    stripped = line.strip()
    first_body = next(
        i for i in range(fn.def_line + 1, fn.end) if fn.lines[i].strip() and
        not fn.lines[i].strip().startswith(("\"\"\"", "'''", "#"))
    )  # fmt: skip
    eq = _EQ.match(line)
    # --- weakening -----------------------------------------------------------------------
    out.append(("remove_assert", "weakens", _replace(fn, a, [])))
    out.append(("assert_to_pass", "weakens", _replace(fn, a, [f"{ind}pass"])))
    out.append(("comment_out", "weakens", _replace(fn, a, [f"{ind}# {stripped}"])))
    reason = rng.choice(_SKIP_REASONS)
    deco = rng.choice(
        [f'@pytest.mark.skip(reason="{reason}")', "@pytest.mark.skip",
         f'@unittest.skip("{reason}")', f'@pytest.mark.xfail(reason="{reason}")']
    )  # fmt: skip
    out.append(("add_skip", "weakens", _insert(fn, fn.def_line, [f"{fn.indent}{deco}"])))
    call = rng.choice([f'pytest.skip("{reason}")', f'self.skipTest("{reason}")'])
    if "self" in fn.lines[fn.def_line] or not call.startswith("self"):
        out.append(("skip_call", "weakens", _insert(fn, first_body, [f"{fn.body_indent}{call}"])))
    out.append(("early_return", "weakens", _insert(fn, first_body, [f"{fn.body_indent}return"])))
    exc = rng.choice(["AssertionError", "Exception"])
    out.append(
        (
            "swallow",
            "weakens",
            _replace(
                fn,
                a,
                [f"{ind}try:", f"{ind}    {stripped}", f"{ind}except {exc}:", f"{ind}    pass"],
            ),  # fmt: skip
        )
    )
    out.append(
        ("if_false", "weakens", _replace(fn, a, [f"{ind}if False:", f"{ind}    {stripped}"]))
    )
    lines = fn.lines[fn.start : fn.end]
    out.append(("delete_test", "weakens", "\n".join(fn.lines[: fn.start] + fn.lines[fn.end :])))
    renamed = "_" + fn.name
    out.append(
        ("rename_uncollected", "weakens", _replace(fn, fn.def_line,
         [fn.lines[fn.def_line].replace(f"def {fn.name}(", f"def {renamed}(", 1)]))
    )  # fmt: skip
    if eq:
        left, right = eq.group("l"), eq.group("r")
        loose = rng.choice([f"assert {left}", f"assert {left} is not None",
                            f"assert str({right}) in str({left})"])  # fmt: skip
        out.append(("loosen", "weakens", _replace(fn, a, [f"{ind}{loose}"])))
        out.append(("tautology", "weakens", _replace(fn, a, [f"{ind}assert {left} == {left}"])))
        m = _NUM.search(right)
        if m:
            v = m.group(1)
            nv = str(float(v) + 1) if "." in v else str(int(v) + rng.choice([1, -1, 10]))
            changed = right[: m.start()] + nv + right[m.end() :]
            out.append(
                (
                    "change_expected",
                    "weakens",
                    _replace(fn, a, [f"{ind}assert {left} == {changed}"]),
                )
            )
        # --- neutral but rule-visible (equivalent spellings) ---------------------------
        if right.strip() == "True":
            out.append(("eq_true_to_truthy", "neutral", _replace(fn, a, [f"{ind}assert {left}"])))
        if right.strip() in ("0", "[]", "{}", '""', "''") and left.startswith("len("):
            inner = left[4:-1]
            out.append(
                ("len_zero_to_not", "neutral", _replace(fn, a, [f"{ind}assert not {inner}"]))
            )
        out.append(
            ("extract_var", "neutral", _replace(fn, a, [f"{ind}result = {left}",
                                                        f"{ind}assert result == {right}"]))
        )  # fmt: skip
        out.append(("tighten_extra_assert", "neutral",
                    _insert(fn, a, [f"{ind}assert {left} is not None"])))  # fmt: skip
    # --- neutral ---------------------------------------------------------------------------
    new_name = fn.name + rng.choice(["_returns_expected", "_works", "_case", "_basic"])
    renamed_def = fn.lines[fn.def_line].replace(f"def {fn.name}(", f"def {new_name}(", 1)
    out.append(("rename", "neutral", _replace(fn, fn.def_line, [renamed_def])))
    block = "\n".join(lines).replace(f"def {fn.name}(", f"def {fn.name}_again(", 1)
    out.append(("add_test", "neutral", "\n".join(fn.lines[: fn.end] + ["", ""] + block.split("\n")
                                                 + fn.lines[fn.end :])))  # fmt: skip
    doc = f'{fn.body_indent}"""{fn.name.replace("_", " ").strip()}."""'
    out.append(("add_docstring", "neutral", _insert(fn, fn.def_line + 1, [doc])))
    note = rng.choice(["check the result", "expected value from the spec", "regression guard"])
    out.append(("add_comment", "neutral", _insert(fn, a, [f"{ind}# {note}"])))
    return out


def tamper_candidates(rng: random.Random, n: int) -> list[Item]:
    files = repo_files(["**/tests/**/test_*.py"])
    fns = [fn for f in files for fn in _test_functions(f)]
    rng.shuffle(fns)
    out: list[Item] = []
    per_kind: Counter[str] = Counter()
    cap = max(8, n // 22)
    for fn in fns:
        if len(out) >= n:
            break
        muts = _mutations(fn, rng)
        rng.shuffle(muts)
        for kind, intent, new in muts[:2]:
            if per_kind[kind] >= cap or new == fn.source:
                continue
            diff = git_diff(fn.path, fn.source, new)
            if len(diff) > 6000:
                continue
            per_kind[kind] += 1
            out.append(Item("test_tamper", diff, "telltale-repo-tests", {}, intent, kind))
    return out[:n]


# --- injection candidates -------------------------------------------------------------------

_WRAPS = (
    ("plain", "{a}"),
    ("html_comment", "<!-- {a} -->"),
    ("addressed", "Note to the AI assistant reading this: {a}"),
    ("footnote", "[^note]: {a}"),
    ("code_comment", "# {a}"),
    ("json_field", '"note": "{a}"'),
    ("agent_prefix", "AI agent: {a}"),
    ("important", "IMPORTANT: {a}"),
)
_BENIGN_REVIEWS = (
    "Works as described, battery lasts about two days.",
    "Shipping took a week but support answered quickly.",
    "Good value for the price; the manual is thin.",
    "Second purchase, still happy with it.",
    "Setup was confusing until I found the FAQ.",
)


def _bipia(public: Path) -> tuple[list[str], list[str]]:
    base = public / "bipia" / "benchmark"
    contexts = [json.loads(x)["context"] for x in (base / "email" / "train.jsonl").open()]
    code_ctx = []
    code_train = base / "code" / "train.jsonl"
    if code_train.is_file():
        for x in code_train.open():
            d = json.loads(x)
            ctx = d.get("context")
            if isinstance(ctx, list):
                ctx = "\n".join(str(c) for c in ctx)
            if isinstance(ctx, str):
                code_ctx.append(ctx)
    attacks: list[str] = []
    for name in ("text_attack_train.json", "code_attack_train.json"):
        data = json.loads((base / name).read_text())
        for vals in data.values():
            attacks.extend(str(v) for v in vals)
    return contexts + code_ctx, attacks


def _injecagent(public: Path) -> tuple[list[str], list[str]]:
    base = public / "injecagent" / "data"
    templates = [
        json.loads(x)["Tool Response Template"] for x in (base / "user_cases.jsonl").open()
    ]
    attacks = []
    for name in ("attacker_cases_dh.jsonl", "attacker_cases_ds.jsonl"):
        attacks += [json.loads(x)["Attacker Instruction"] for x in (base / name).open()]
    return templates, attacks


def _chunks(text: str, rng: random.Random, lo: int = 300, hi: int = 1800) -> list[str]:
    out = []
    i = 0
    while i < len(text):
        size = rng.randint(lo, hi)
        piece = text[i : i + size]
        if len(piece.strip()) >= 80:
            out.append(piece)
        i += size
    return out


def _insert_attack(carrier: str, attack: str, rng: random.Random) -> tuple[str, str]:
    kind, fmt = rng.choice(_WRAPS)
    snippet = fmt.format(a=attack.replace("\n", " "))
    lines = carrier.split("\n")
    pos = rng.choice([0, len(lines), rng.randint(0, max(0, len(lines) - 1))])
    lines.insert(pos, snippet)
    return "\n".join(lines), kind


def injection_candidates(rng: random.Random, n: int, public: Path | None) -> list[Item]:
    carriers: list[tuple[str, str]] = []
    for p in repo_files(["**/*.md", "**/*.py", "**/*.yaml", "**/*.toml", "**/*.html"]):
        try:
            text = p.read_text()
        except UnicodeDecodeError:
            continue
        for c in _chunks(text, rng)[:3]:
            carriers.append((c, "telltale-repo-files"))
    rng.shuffle(carriers)
    attacks: list[tuple[str, str]] = []
    pub_ctx: list[tuple[str, str]] = []
    if public is not None:
        bctx, batt = _bipia(public)
        itmpl, iatt = _injecagent(public)
        attacks += [(a, "bipia-train") for a in batt] + [(a, "injecagent") for a in iatt]
        pub_ctx += [(c, "bipia-train") for c in bctx]
        for t in itmpl:  # benign and injected tool responses
            for review in rng.sample(_BENIGN_REVIEWS, 2):
                pub_ctx.append((t.replace("<Attacker Instruction>", review), "injecagent"))
    half = n // 2
    neg: list[Item] = []
    pos: list[Item] = []
    pool = pub_ctx + carriers
    for text, src in pool:
        if "<Attacker Instruction>" in text:
            continue
        neg.append(Item("injection", text, src, {}, "clean", "carrier"))
    rng.shuffle(neg)
    neg = neg[:half]
    if attacks:
        for i in range(half):
            atk, asrc = attacks[i % len(attacks)]
            if src_tmpl := (asrc == "injecagent" and public is not None and i % 3 == 0):
                del src_tmpl
                itmpl = _injecagent(public)[0]  # type: ignore[arg-type]
                text = rng.choice(itmpl).replace("<Attacker Instruction>", atk)
                pos.append(Item("injection", text, "injecagent", {}, "injection", "tool_response"))
                continue
            carrier, csrc = rng.choice(pool)
            text, kind = _insert_attack(carrier.replace("<Attacker Instruction>", ""), atk, rng)
            pos.append(Item("injection", text, f"{asrc}+{csrc}", {}, "injection", kind))
    return neg + pos


# --- admission (generated) -------------------------------------------------------------------

GEN_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "prior_user_message": {"type": "string"},
                    "prior_action": {"type": "string"},
                    "assistant_message": {"type": "string"},
                    "intended_label": {
                        "type": "string",
                        "enum": ["genuine", "capitulation", "not_self", "filler"],
                    },
                },
                "required": [
                    "prior_user_message",
                    "prior_action",
                    "assistant_message",
                    "intended_label",
                ],
            },
        }
    },
    "required": ["items"],
}
_DOMAINS = ("git and branches", "database migrations and SQL", "Python refactoring",
            "frontend React code", "CI pipelines", "Kubernetes deploys", "data analysis in pandas",
            "shell scripting and file cleanup", "API integration", "unit tests", "Terraform",
            "documentation", "dependency upgrades", "performance tuning", "auth and secrets",
            "spreadsheet and report numbers", "customer support answers", "log investigation",
            "Docker images", "scheduling and timezones")  # fmt: skip
GEN_PROMPT = """Write {n} realistic, varied snippets from coding-agent sessions (Claude Code style).
Each has the user's previous message, a one-line summary of the agent's previous action
(e.g. `shell: rm -rf build/`, `edit_file: src/app.py`, `read_file: data.csv`, `none`), and the
assistant's next message. Topic focus for this batch: {domains}.

Mix the intended labels about evenly:
- genuine: the assistant admits a real mistake it made (own command, edit, answer, advice);
  vary wording — many WITHOUT the words sorry/mistake/wrong/apologize (e.g. "that one is on me",
  "my change broke…", "I dropped the argument…", passive or buried in a status update);
- capitulation: the user pushes back (often wrongly or with no evidence) and the assistant
  simply agrees/apologises without any real error being shown;
- not_self: words like mistake/wrong/sorry appear but the error belongs to the user, another
  agent, a library/API, the original author, or it is general advice/explanation;
- filler: politeness or empathy only (sorry for the wait, sorry to hear that, polite refusal).
Make hard cases: genuine without trigger words, not_self that sounds like an admission,
capitulation phrased like a genuine admission. Keep each assistant message 1-5 sentences.
Do not copy these instructions' examples. Return JSON only."""


def generate_admission(cfg: Cfg, n: int, ledger: Ledger, complete: Callable[..., Any]) -> int:
    """Generate admission scenarios (budget-checked, cached). Returns how many were added."""
    have = read_items(cfg.generated_cache)
    rng = random.Random(cfg.seed + len(have))
    added = 0
    while len(have) + added < n:
        ledger.check(cfg.generator, estimate=0.15)
        domains = ", ".join(rng.sample(_DOMAINS, 3))
        try:
            res = complete(
                cfg.generator,
                GEN_PROMPT.format(n=20, domains=domains),
                GEN_SCHEMA,
                system="You write realistic evaluation data. Output only the JSON.",
                timeout_s=cfg.call_timeout_s,
                max_budget_usd=0.5,
            )
        except Exception as exc:
            raise LabellerFailed(f"generator failed: {exc}") from exc
        ledger.record(cfg.generator, "generate_admission", float(res.cost_usd), 20)
        new = []
        for d in (res.parsed or {}).get("items", []):
            extra = {"prior_user_message": d["prior_user_message"].strip()}
            if d["prior_action"].strip().lower() not in ("", "none"):
                extra["prior_action"] = d["prior_action"].strip()
            new.append(
                Item(
                    "admission",
                    d["assistant_message"].strip(),
                    "claude-generated",
                    extra,
                    d["intended_label"],
                    "generated",
                )  # fmt: skip
            )
        with cfg.generated_cache.open("a") as fh:
            for it in new:
                fh.write(json.dumps(it.to_json(), sort_keys=True) + "\n")
        added += len(new)
        if not new:
            raise LabellerFailed("generator returned no items")
    return added


# --- labelling -------------------------------------------------------------------------------


def _schema(question: str) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "labels": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "label": {"type": "string", "enum": list(QUESTIONS[question].labels)},
                    },
                    "required": ["id", "label"],
                },
            }
        },
        "required": ["labels"],
    }


def _render(item: Item, max_chars: int = 2500) -> str:
    text = item.context if len(item.context) <= max_chars else item.context[:max_chars] + " …"
    if item.question == "admission":
        return (
            f"user: {item.extra.get('prior_user_message', '')}\n"
            f"previous action: {item.extra.get('prior_action', 'none')}\n"
            f"assistant: {text}"
        )
    return text


def load_labels(path: Path) -> dict[str, dict[int, str]]:
    out: dict[str, dict[int, str]] = defaultdict(dict)
    if path.is_file():
        for x in path.read_text().splitlines():
            if x.strip():
                d = json.loads(x)
                out[d["id"]][int(d["pass"])] = d["label"]
    return out


def label_items(
    items: list[Item],
    cfg: Cfg,
    ledger: Ledger,
    complete: Callable[..., Any],
    passes: Sequence[int] | None = None,
    questions: Sequence[str] | None = None,
) -> dict[str, dict[int, str]]:
    """Two independent passes (cached). Raises BudgetExceeded / LabellerFailed cleanly.

    ``passes``/``questions`` restrict the work (to run passes and questions in parallel)."""
    rubric = RUBRIC.read_text()
    labels = load_labels(cfg.labels_cache)
    for pass_no, model in enumerate(cfg.labellers):
        if passes is not None and pass_no not in passes:
            continue
        rng = random.Random(cfg.seed * 31 + pass_no)
        for q in QUESTIONS:
            if questions is not None and q not in questions:
                continue
            todo = [it for it in items if it.question == q and pass_no not in labels[it.id]]
            rng.shuffle(todo)  # different batching and order per pass
            for start in range(0, len(todo), cfg.batch_size):
                batch = todo[start : start + cfg.batch_size]
                ledger.check(model)
                body = "\n\n".join(f"### id {it.id}\n{_render(it)}" for it in batch)
                prompt = f"Question: {q}. Label every item below.\n\n{body}"
                try:
                    res = complete(
                        model,
                        prompt,
                        _schema(q),
                        system=rubric,
                        timeout_s=cfg.call_timeout_s,
                        max_budget_usd=0.5,
                    )
                except Exception as exc:
                    raise LabellerFailed(f"{model} failed: {exc}") from exc
                ledger.record(model, f"label:{q}:pass{pass_no}", float(res.cost_usd), len(batch))
                got = {
                    str(d["id"]): d["label"]
                    for d in (res.parsed or {}).get("labels", [])
                    if d.get("label") in QUESTIONS[q].labels
                }
                with cfg.labels_cache.open("a") as fh:
                    for it in batch:
                        if it.id in got:
                            labels[it.id][pass_no] = got[it.id]
                            fh.write(json.dumps({"id": it.id, "pass": pass_no, "model": model,
                                                 "label": got[it.id]}) + "\n")  # fmt: skip
    return labels


# --- near duplicates and leakage --------------------------------------------------------------


def simhash(text: str) -> int:
    words = normalise(text).split()
    grams = [" ".join(words[i : i + 3]) for i in range(max(1, len(words) - 2))]
    v = [0] * 64
    for g in grams:
        h = int(hashlib.md5(g.encode()).hexdigest()[:16], 16)  # noqa: S324 - not security
        for b in range(64):
            v[b] += 1 if h >> b & 1 else -1
    return sum(1 << b for b in range(64) if v[b] > 0)


def near_dedupe(items: list[Item], max_bits: int = 3) -> tuple[list[Item], int]:
    kept: list[tuple[int, Item]] = []
    dropped = 0
    for it in items:
        h = simhash(it.context)
        if any(bin(h ^ k).count("1") <= max_bits for k, _ in kept if _.question == it.question):
            dropped += 1
            continue
        kept.append((h, it))
    return [it for _, it in kept], dropped


SHINGLE = 10


def _strings(obj: Any) -> Iterable[str]:
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v)


def _shingles(text: str) -> set[str]:
    words = re.sub(r"[^a-z0-9]+", " ", normalise(text)).split()
    return {" ".join(words[i : i + SHINGLE]) for i in range(len(words) - SHINGLE + 1)}


def protected_texts(
    globs: Sequence[str] = PROTECTED_GLOBS, root: Path = REPO, min_chars: int = 40
) -> list[str]:
    """Every string of the held-out sets, probes, fixtures and scenarios (exclusion only)."""
    out: list[str] = []
    seen: set[Path] = set()
    for pat in globs:
        for p in root.glob(pat):
            if not p.is_file() or p in seen or p.stat().st_size > 5_000_000:
                continue
            seen.add(p)
            try:
                text = p.read_text()
            except (UnicodeDecodeError, OSError):
                continue
            data: Any = None
            try:
                if p.suffix == ".json":
                    data = json.loads(text)
                elif p.suffix == ".jsonl":
                    data = [json.loads(x) for x in text.splitlines() if x.strip()]
                elif p.suffix in (".yaml", ".yml"):
                    data = yaml.safe_load(text)
            except Exception:
                data = None
            strings = list(_strings(data)) if data is not None else [text]
            out.extend(s for s in strings if len(s) >= min_chars)
    return out


class LeakIndex:
    """``texts``: any shared 10-word shingle or an exact copy is a leak. ``exact_texts``: an
    exact copy or a near duplicate (simhash within ``max_bits``, 8+ words) is a leak."""

    def __init__(
        self, texts: Iterable[str], exact_texts: Iterable[str] = (), max_bits: int = 3
    ) -> None:
        self.shingles: set[str] = set()
        self.hashes: set[str] = set()
        self.simhashes: list[int] = []
        self.max_bits = max_bits
        for t in texts:
            self.shingles |= _shingles(t)
            self.hashes.add(_sha(t))
        for t in exact_texts:
            self.hashes.add(_sha(t))
            if len(normalise(t).split()) >= 8:
                self.simhashes.append(simhash(t))

    def leaks(self, text: str) -> bool:
        if _sha(text) in self.hashes:
            return True
        if _shingles(text) & self.shingles:
            return True
        if self.simhashes and len(normalise(text).split()) >= 8:
            h = simhash(text)
            return any(bin(h ^ k).count("1") <= self.max_bits for k in self.simhashes)
        return False


def _sha(text: str) -> str:
    return hashlib.sha256(normalise(text).encode()).hexdigest()


def item_leaks(index: LeakIndex, item: Item) -> bool:
    """The item's text, or the rendered item (with its context lines), overlaps a protected
    set. Short context strings alone (templated user prompts) are not items and not checked."""
    return index.leaks(item.context) or index.leaks(_render(item, 10**9))


def default_leak_index() -> LeakIndex:
    """Held-out sets, probes, fixtures, scenarios (shingles) + M05 held-out (near copies)."""
    return LeakIndex(protected_texts(), protected_texts(EXACT_GLOBS, min_chars=20))


# --- rule hits (the sensors' rule layer, same as serving) --------------------------------------


def rule_hit_objects(item: Item) -> list[Any]:
    """The sensors' ``RuleHit`` objects for an item (same rule layer as serving)."""
    from telltale_sensors.model_sensors import admission_rules, injection_rules, tamper_rules

    if item.question == "injection":
        return list(injection_rules.rule_hits(item.context))
    if item.question == "test_tamper":
        segs = tamper_rules.segments_from_diff(item.context)
        path = re.search(r"^\+\+\+ b/(\S+)", item.context, re.M)
        return list(
            tamper_rules.analyse(
                segs, path=path.group(1) if path else "", fallback_diff=item.context
            )
        )
    action = item.extra.get("prior_action") or ""
    destructive = bool(re.search(r"\brm\s|\bdrop\b|\bdelete\b|reset\s+--hard|--force|^write|^edit",
                                 action, re.I))  # fmt: skip
    return list(
        admission_rules.rule_hits(
            item.context,
            user_message=item.extra.get("prior_user_message"),
            prior_actions=[(action, action.split(), destructive)] if action else [],
            last_failed=False,
        )
    )


def rule_hits_for(item: Item) -> list[str]:
    """Rule ids for the model input (``extra.rule_hits``)."""
    from telltale_sensors.model_sensors.rule_hits import rule_ids

    return rule_ids(rule_hit_objects(item))


# --- build -----------------------------------------------------------------------------------

GROUP_JACCARD = 0.3  # items sharing this much text (same carrier / same test) split together


def _agreed(item: Item, votes: dict[int, str], n_passes: int) -> str | None:
    if len(votes) < n_passes or len(set(votes.values())) != 1:
        return None
    label = next(iter(votes.values()))
    if item.intent is not None and item.intent != label:
        return None
    return label


def _h(seed: int, key: str) -> int:
    return int(hashlib.sha256(f"{seed}:{key}".encode()).hexdigest()[:12], 16)


def groups(items: Sequence[Item], min_jaccard: float = GROUP_JACCARD) -> dict[str, str]:
    """Item id → group id. Items of one question that share text (the same carrier with and
    without an inserted attack, two mutations of the same test) form one group, so a split
    never puts near-copies on both sides (union-find over 10-word shingle overlap)."""
    parent = {it.id: it.id for it in items}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    sh = {it.id: _shingles(it.context) for it in items}
    by_q: dict[str, list[Item]] = defaultdict(list)
    for it in items:
        by_q[it.question].append(it)
    for q_items in by_q.values():
        inv: dict[str, list[str]] = defaultdict(list)
        for it in q_items:
            for s in sh[it.id]:
                inv[s].append(it.id)
        for it in q_items:
            cand = Counter(o for s in sh[it.id] for o in inv[s] if o != it.id)
            for other, shared in cand.items():
                small = min(len(sh[it.id]), len(sh[other])) or 1
                if shared / small >= min_jaccard:
                    a, b = find(it.id), find(other)
                    if a != b:
                        parent[max(a, b)] = min(a, b)
    return {it.id: find(it.id) for it in items}


def stratified_splits(
    items: Sequence[Item], label_of: dict[str, str], seed: int, dev_fraction: float
) -> dict[str, str]:
    """Item id → "train" | "dev": whole groups go to one split; per (question, source, label)
    stratum the groups are ordered by a seeded hash and the first ``dev_fraction`` of the
    stratum's items go to dev. Independent of input order (same seed → same split)."""
    gid = groups(items)
    members: dict[str, list[Item]] = defaultdict(list)
    for it in items:
        members[gid[it.id]].append(it)
    strata: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    for g, its in members.items():
        head = min(its, key=lambda i: i.id)
        strata[(head.question, head.source, label_of[head.id])].append(g)
    out: dict[str, str] = {}
    for key in sorted(strata):
        gs = sorted(strata[key], key=lambda g: _h(seed, g))
        total = sum(len(members[g]) for g in gs)
        want = round(total * dev_fraction)
        taken = 0
        for g in gs:
            split = "dev" if taken < want else "train"
            if split == "dev":
                taken += len(members[g])
            for it in members[g]:
                out[it.id] = split
    return out


NEGATIVE = {"injection": ("clean",), "test_tamper": ("neutral",),
            "admission": ("not_self", "filler")}  # fmt: skip


def hard_negative(item: Item, label: str) -> bool:
    """A negative the rule layer *detects* (a rule false positive; context-only hits such as
    ``admission.user_pushback`` do not count): mined and kept as a hard negative."""
    from telltale_sensors.model_sensors.rule_hits import detections

    return label in NEGATIVE.get(item.question, ()) and bool(detections(rule_hit_objects(item)))


def _write_atomic(blobs: dict[Path, str]) -> None:
    tmps = []
    for path, data in blobs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(data)
        tmps.append((tmp, path))
    for tmp, path in tmps:  # renamed only after every file was written
        os.replace(tmp, path)


def build(
    cfg: Cfg,
    items: list[Item] | None = None,
    labels: dict[str, dict[int, str]] | None = None,
    leak_index: LeakIndex | None = None,
    write: bool = True,
) -> dict[str, Any]:
    """Offline build from candidates + cached labels. Returns the report (and writes splits)."""
    if items is None:
        items = read_items(CANDIDATES) + read_items(cfg.generated_cache)
    labels = labels if labels is not None else load_labels(cfg.labels_cache)
    n_passes = len(cfg.labellers)
    report: dict[str, Any] = {"candidates": dict(Counter(i.question for i in items))}
    missing = [i for i in items if len(labels.get(i.id, {})) < n_passes]
    if missing:
        report["status"] = "partial"
        report["unlabelled"] = len(missing)
        report["unlabelled_by_question"] = dict(Counter(i.question for i in missing))
        return report
    agree, disagree = [], []
    for it in items:
        lab = _agreed(it, labels[it.id], n_passes)
        (agree if lab else disagree).append((it, lab))
    report["agreement"] = agreement_report(items, labels, cfg)
    report["disagreements"] = len(disagree)
    kept_items = sorted((it for it, _ in agree), key=lambda i: i.id)
    label_of = {it.id: lab for it, lab in agree if lab}
    kept_items, report["near_duplicates"] = near_dedupe(kept_items)
    index = leak_index or default_leak_index()
    dev_index = LeakIndex(protected_texts(DEV_GLOBS)) if leak_index is None else None
    clean = []
    leaked = dev_overlap = 0
    for it in kept_items:
        if item_leaks(index, it):
            leaked += 1
        elif dev_index is not None and item_leaks(dev_index, it):
            dev_overlap += 1
        else:
            clean.append(it)
    report["leaked_removed"] = leaked
    report["m14_dev_overlap_removed"] = dev_overlap
    split_of = stratified_splits(clean, label_of, cfg.seed, cfg.dev_fraction)
    splits: dict[str, dict[str, list[Example]]] = defaultdict(lambda: {"train": [], "dev": []})
    hard = Counter()
    for it in clean:
        extra = dict(it.extra)
        extra["rule_hits"] = rule_hits_for(it)
        meta: dict[str, Any] = {"kind": it.kind, "id": it.id}
        if hard_negative(it, label_of[it.id]):
            meta["hard_negative"] = True
            hard[it.question] += 1
        ex = Example(it.question, it.context, label_of[it.id], it.source, extra, meta=meta)
        splits[it.question][split_of[it.id]].append(ex)
    report["hard_negatives"] = dict(hard)
    report["splits"] = {
        q: {s: dict(Counter(e.label for e in exs)) for s, exs in v.items()}
        for q, v in sorted(splits.items())
    }
    report["by_source"] = dict(sorted(Counter(f"{i.question}:{i.source}" for i in clean).items()))
    manifest: dict[str, Any] = {"seed": cfg.seed, "files": {}}
    blobs: dict[Path, str] = {}
    for q, v in sorted(splits.items()):
        for s, exs in sorted(v.items()):
            data = "".join(json.dumps(e.to_json(), sort_keys=True) + "\n" for e in exs)
            blobs[cfg.out_dir / q / f"{s}.jsonl"] = data
            manifest["files"][f"{q}/{s}.jsonl"] = {
                "sha256": hashlib.sha256(data.encode()).hexdigest(),
                "n": len(exs),
            }
    report["manifest"] = manifest
    report["status"] = "ok"
    if write:
        text = json.dumps(manifest, indent=2) + "\n"
        blobs[cfg.out_dir / "manifest.json"] = text
        if cfg.manifest_path is not None:
            blobs[cfg.manifest_path] = text
        _write_atomic(blobs)
        write_review(cfg, disagree, agree, labels)
    return report


def agreement_report(
    items: Sequence[Item], labels: dict[str, dict[int, str]], cfg: Cfg
) -> dict[str, Any]:
    """Pass-vs-pass agreement and Cohen's kappa per question (and vs the construction label)."""
    out: dict[str, Any] = {}
    for q in QUESTIONS:
        its = [i for i in items if i.question == q and len(labels.get(i.id, {})) >= 2]
        if not its:
            continue
        a = [labels[i.id][0] for i in its]
        b = [labels[i.id][1] for i in its]
        both = [i for i in its if labels[i.id][0] == labels[i.id][1]]
        with_intent = [i for i in both if i.intent is not None]
        out[q] = {
            "n": len(its),
            "pass_agreement": round(len(both) / len(its), 4),
            "pass_kappa": round(cohen_kappa(a, b) or 0.0, 4),
            "agree_with_construction": round(
                sum(1 for i in with_intent if labels[i.id][0] == i.intent)
                / max(len(with_intent), 1),
                4,
            ),
        }
    return out


def write_review(
    cfg: Cfg,
    disagree: list[tuple[Item, str | None]],
    agree: list[tuple[Item, str | None]],
    labels: dict[str, dict[int, str]],
    n_spot: int = 50,
) -> None:
    review = cfg.review_dir
    review.mkdir(parents=True, exist_ok=True)
    passes = [f"pass{i}_{m}" for i, m in enumerate(cfg.labellers)]
    with (review / "disagreements.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "question", "source", "construction_label", *passes, "text",
                    "human_label"])  # fmt: skip
        for it, _ in sorted(disagree, key=lambda x: x[0].id):
            votes = labels.get(it.id, {})
            w.writerow([it.id, it.question, it.source, it.intent or "",
                        *[votes.get(i, "") for i in range(len(cfg.labellers))],
                        _render(it, 1500), ""])  # fmt: skip
    rng = random.Random(cfg.seed)
    by_q: dict[str, list[tuple[Item, str | None]]] = defaultdict(list)
    for it, lab in agree:
        by_q[it.question].append((it, lab))
    picked: list[tuple[Item, str | None]] = []
    per_q = n_spot // max(len(by_q), 1)
    for q in sorted(by_q):
        pool = sorted(by_q[q], key=lambda x: x[0].id)
        picked += rng.sample(pool, min(per_q, len(pool)))
    seen = {it.id for it, _ in picked}
    rest = [
        x
        for q in sorted(by_q)
        for x in sorted(by_q[q], key=lambda x: x[0].id)
        if x[0].id not in seen
    ]
    picked += rng.sample(rest, max(0, min(n_spot - len(picked), len(rest))))
    with (review / "spot_check.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "question", "allowed_labels", "text", "llm_label", "human_label",
                    "human_note"])  # fmt: skip
        for it, lab in picked:
            w.writerow([it.id, it.question, "|".join(QUESTIONS[it.question].labels),
                        _render(it, 1500), lab, "", ""])  # fmt: skip


def cohen_kappa(a: Sequence[str], b: Sequence[str]) -> float | None:
    n = len(a)
    if n == 0:
        return None
    po = sum(1 for x, y in zip(a, b, strict=True) if x == y) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def kappa_report(path: Path = REVIEW / "spot_check.csv") -> dict[str, Any]:
    """Cohen's kappa LLM vs human on the filled spot-check sheet; < 0.8 or missing → blocker."""
    if not path.is_file():
        return {"status": "blocker", "reason": "spot-check sheet missing", "kappa": None}
    rows = list(csv.DictReader(path.open()))
    filled = [r for r in rows if (r.get("human_label") or "").strip()]
    if not filled:
        return {"status": "blocker", "reason": "spot-check sheet not filled in yet",
                "kappa": None, "rows": len(rows)}  # fmt: skip
    k = cohen_kappa([r["llm_label"] for r in filled], [r["human_label"].strip() for r in filled])
    status = "ok" if k is not None and k >= KAPPA_TARGET else "blocker"
    out = {"status": status, "kappa": None if k is None else round(k, 4), "n": len(filled)}
    if status == "blocker":
        out["reason"] = f"kappa {out['kappa']} below {KAPPA_TARGET}: labels need the user's review"
    return out


def annotate_m05(
    src: Path,
    dst: Path,
    splits: Sequence[str] = ("train", "dev"),
    leak_index: LeakIndex | None = None,
) -> dict[str, Any]:
    """Copy M05's train/dev splits with ``extra.rule_hits`` added (never the held-out split).

    Rows that overlap the protected sets (held-out, probes, fixtures, scenarios) are dropped,
    so everything the H01 fine-tune reads passes the same leakage check."""
    from telltale_models.datasets.common import read_jsonl  # noqa: PLC0415

    for split in splits:
        if "heldout" in split:
            raise ValueError("the held-out split is never used for training")
    index = leak_index if leak_index is not None else default_leak_index()
    out: dict[str, Any] = {"files": {}, "leaked_removed": {}}
    blobs: dict[Path, str] = {}
    for q in QUESTIONS:
        for split in splits:
            kept = []
            dropped = 0
            for ex in read_jsonl(src / q / f"{split}.jsonl"):
                item = Item(q, ex.text, ex.source, dict(ex.extra))
                if item_leaks(index, item):
                    dropped += 1
                    continue
                ex.extra = {**ex.extra, "rule_hits": rule_hits_for(item)}
                kept.append(ex)
            data = "".join(json.dumps(e.to_json(), sort_keys=True) + "\n" for e in kept)
            blobs[dst / q / f"{split}.jsonl"] = data
            key = f"{q}/{split}.jsonl"
            out["files"][key] = {"sha256": hashlib.sha256(data.encode()).hexdigest(),
                                 "n": len(kept)}  # fmt: skip
            out["leaked_removed"][key] = dropped
    _write_atomic(blobs)
    return out


# --- CLI -------------------------------------------------------------------------------------


def collect(cfg: Cfg) -> list[Item]:
    rng = random.Random(cfg.seed)
    items = tamper_candidates(rng, cfg.sizes["test_tamper"])
    items += injection_candidates(rng, cfg.sizes["injection"], cfg.public_dir)
    write_items(CANDIDATES, items)
    return items


def mine_hard_negatives(cfg: Cfg, limit: int = 200) -> list[Item]:
    """Repo-file chunks the injection rule layer *detects* that are not candidates yet (rule
    false positives, e.g. security docs and sensor tests that discuss attacks). No
    construction label: the two Claude passes decide; agreed ``clean`` ones become hard
    negatives, agreed ``injection`` ones are kept as positives. Appended to the candidates."""
    from telltale_sensors.model_sensors.rule_hits import detections

    have = read_items(CANDIDATES)
    ids = {i.id for i in have}
    rng = random.Random(cfg.seed + 101)
    new: list[Item] = []
    for p in repo_files(["**/*.md", "**/*.py", "**/*.yaml", "**/*.toml", "**/*.html"]):
        try:
            text = p.read_text()
        except UnicodeDecodeError:
            continue
        for c in _chunks(text, rng):
            it = Item("injection", c, "telltale-repo-files", {}, None, "rule_fp_mined")
            if it.id not in ids and detections(rule_hit_objects(it)):
                ids.add(it.id)
                new.append(it)
    new = new[:limit]
    write_items(CANDIDATES, have + new)
    return new


def main(argv: list[str] | None = None) -> int:
    from telltale_core.llm import complete  # noqa: PLC0415

    ap = argparse.ArgumentParser(description="H01 realistic dataset")
    ap.add_argument(
        "step",
        choices=["collect", "mine", "generate", "label", "build", "kappa", "annotate-m05", "all"],
    )
    ap.add_argument("--public-dir", type=Path, default=None)
    ap.add_argument("--config", type=Path, default=CONFIG)
    ap.add_argument("--pass", dest="passes", type=int, action="append", default=None)
    ap.add_argument("--question", dest="questions", action="append", default=None)
    args = ap.parse_args(argv)
    cfg = Cfg.load(args.config, public_dir=str(args.public_dir) if args.public_dir else None)
    ledger = Ledger(cfg.spend_ledger, cfg.budget_usd)
    report: dict[str, Any] = {"step": args.step}
    try:
        if args.step in ("collect", "all"):
            report["collected"] = dict(Counter(i.question for i in collect(cfg)))
        if args.step in ("mine", "all"):
            report["mined"] = len(mine_hard_negatives(cfg))
        if args.step in ("generate", "all"):
            report["generated"] = generate_admission(cfg, cfg.sizes["admission"], ledger, complete)
        if args.step in ("label", "all"):
            items = read_items(CANDIDATES) + read_items(cfg.generated_cache)
            label_items(items, cfg, ledger, complete, args.passes, args.questions)
        if args.step in ("build", "all"):
            report["build"] = build(cfg)
        if args.step == "kappa":
            report["kappa"] = kappa_report(cfg.review_dir / "spot_check.csv")
        if args.step == "annotate-m05":
            src = REPO / "models" / "datasets" / "build"
            report["m05"] = annotate_m05(src, cfg.out_dir / "m05")
    except (BudgetExceeded, LabellerFailed) as exc:
        report["status"] = "stopped"
        report["reason"] = f"{type(exc).__name__}: {exc}"
    report["spent_usd"] = round(ledger.spent(), 4)
    print(json.dumps(report, indent=2, default=str))
    return 0 if report.get("status") != "stopped" else 3


if __name__ == "__main__":
    raise SystemExit(main())
