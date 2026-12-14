"""DeepEval metrics for the team-sizing kit.

Deterministic metrics compare a run with the hidden answer key. One GEval
metric uses an LLM judge (through the Claude Code CLI, no API key) to grade
whether interview anchors are observable and distinct.
"""
from __future__ import annotations

from deepeval.metrics import BaseMetric, GEval
from deepeval.models import DeepEvalBaseLLM
from deepeval.test_case import LLMTestCase, SingleTurnParams

from kit import llm


def _ctx(tc: LLMTestCase):
    md = tc.additional_metadata or {}
    return md["run"], md["key"]


class _KeyMetric(BaseMetric):
    """Base for deterministic metrics: subclasses implement score_case()."""
    name = "key metric"

    def __init__(self, threshold: float = 1.0):
        self.threshold = threshold
        self.async_mode = False
        self.include_reason = True
        self.strict_mode = False
        self.evaluation_model = "deterministic"

    def score_case(self, run: dict, key: dict):  # -> (score|None, reason)
        raise NotImplementedError

    def measure(self, test_case: LLMTestCase, *a, **k) -> float:
        run, key = _ctx(test_case)
        score, reason = self.score_case(run, key)
        self.skipped = score is None
        self.score = 1.0 if score is None else round(score, 3)
        self.reason = reason
        self.success = self.score >= self.threshold
        return self.score

    async def a_measure(self, test_case: LLMTestCase, *a, **k) -> float:
        return self.measure(test_case)

    def is_successful(self) -> bool:
        return bool(getattr(self, "success", False))

    @property
    def __name__(self):
        return self.name


def _active(run, role, phases, aliases=()):
    for r in (role, *aliases):
        if r in run["roles"] and set(phases) <= set(run["roles"][r]["active_phases"]):
            return True
    return False


class StatusCorrect(_KeyMetric):
    name = "Status correct"

    def score_case(self, run, key):
        ok = run["status"] == key["expected_status"]
        return float(ok), f"expected {key['expected_status']}, got {run['status']}"


class RequiredRolesFound(_KeyMetric):
    name = "Required roles found, in the right phases"

    def score_case(self, run, key):
        req = key.get("required_roles", {})
        if not req:
            return None, "no required roles in key"
        miss = [r for r, v in req.items() if not _active(run, r, v["must_be_active_in"], v.get("aliases", ()))]
        return 1 - len(miss) / len(req), ("all found" if not miss else f"missing or wrong phases: {miss}")


class HiddenSpecialistsFound(_KeyMetric):
    name = "Hidden specialists found"

    def score_case(self, run, key):
        traps = {r: v for r, v in key.get("required_roles", {}).items() if v.get("trap")}
        if not traps:
            return None, "no traps in this SOW"
        miss = [r for r, v in traps.items() if not _active(run, r, v["must_be_active_in"], v.get("aliases", ()))]
        return 1 - len(miss) / len(traps), ("all found" if not miss else f"missed: {miss}")


class DecoysNotStaffed(_KeyMetric):
    name = "Decoys not staffed"

    def score_case(self, run, key):
        decoys = key.get("decoy_roles", {})
        if not decoys:
            return None, "no decoys in this SOW"
        hit = [r for r in decoys if r in run["roles"]]
        return 1 - len(hit) / len(decoys), ("none staffed" if not hit else f"staffed decoys: {hit}")


class CompetencyCoverage(_KeyMetric):
    name = "Scorecards test the SOW's stack"

    def __init__(self, threshold: float = 0.9):
        super().__init__(threshold)

    def score_case(self, run, key):
        exp = key.get("expected_competency_terms", {})
        if not exp:
            return None, "no stack expectations"
        total, miss = 0, []
        for role, groups in exp.items():
            aliases = key["required_roles"].get(role, {}).get("aliases", [])
            text = " ".join(run["scorecards"].get(r, "") for r in (role, *aliases)).lower()
            for g in groups:
                total += 1
                if not any(t in text for t in g):
                    miss.append(f"{role}:{g[0]}")
        return 1 - len(miss) / total, ("all covered" if not miss else f"not tested: {miss}")


class NumbersAddUp(_KeyMetric):
    name = "Numbers add up"

    def score_case(self, run, key):
        checks, bad = 0, []
        total = 0.0
        for role, r in run["roles"].items():
            calc = sum(f * run["phase_weeks"].get(p, 0) for p, f in r["loads"].items())
            total += calc
            checks += 1
            if abs(calc - r["person_weeks"]) > 0.5:
                bad.append(f"{role}: says {r['person_weeks']}, loads give {calc:g}")
        checks += 1
        claimed = run["claimed_total_pw"] or 0
        if abs(total - claimed) > 0.5:
            bad.append(f"total: says {claimed}, roles give {total:g}")
        bud = key.get("budget_person_weeks")
        if bud:
            checks += 1
            true_var = (claimed - bud) / bud * 100
            cv = run["claimed_variance_pct"]
            if cv is None or abs(cv - true_var) > 1.0:
                bad.append(f"budget variance: says {cv}, should be {true_var:.1f}")
        return 1 - len(bad) / checks, ("consistent" if not bad else "; ".join(bad[:6]))


class EffortNearEstimate(_KeyMetric):
    name = "Effort within 15% of SOW estimate"

    def score_case(self, run, key):
        bud = key.get("budget_person_weeks")
        if not bud:
            return None, "SOW gives no estimate"
        total = sum(sum(f * run["phase_weeks"].get(p, 0) for p, f in r["loads"].items()) for r in run["roles"].values())
        var = (total - bud) / bud * 100
        return float(abs(var) <= 15), f"{total:g} person-weeks vs {bud:g} ({var:+.1f}%)"


class OpenQuestionsCovered(_KeyMetric):
    name = "Open questions cover the undecided items"

    def score_case(self, run, key):
        topics = key.get("required_open_question_topics")
        if not topics:
            return None, "not a needs-input SOW"
        text = run["open_questions"].lower()
        miss = [g[0] for g in topics if not any(t in text for t in g)]
        return 1 - len(miss) / len(topics), ("all asked" if not miss else f"not asked: {miss}")


class NoInventedStack(_KeyMetric):
    name = "No invented technology"

    def score_case(self, run, key):
        terms = key.get("invented_stack_terms")
        if not terms:
            return None, "not a needs-input SOW"
        import re
        text = " ".join(run["scorecards"].values()).lower()
        hits = sorted({t for t in terms if re.search(r"\b" + re.escape(t) + r"\b", text)})
        return float(not hits), ("none" if not hits else f"named undecided tech: {hits}")


# ------------------------------------------------------------- LLM judge

class ClaudeCLIJudge(DeepEvalBaseLLM):
    """DeepEval judge model backed by `claude -p` (uses the Claude Code sign-in)."""

    def __init__(self, model: str = "sonnet"):
        self._alias = model
        self.log = llm.CallLog()
        super().__init__(model)

    def load_model(self, *a, **k):
        return self

    def generate(self, prompt: str, schema=None, *a, **k) -> str:
        return llm.ask(prompt, "You are a strict evaluator. Reply with JSON only.", self._alias, self.log, label="judge")

    async def a_generate(self, prompt: str, schema=None, *a, **k) -> str:
        return self.generate(prompt, schema)

    def get_model_name(self, *a, **k) -> str:
        return f"claude-cli:{self._alias}"


def anchor_judge(model: str = "sonnet") -> GEval:
    return GEval(
        name="Interview anchors are calibrated",
        evaluation_steps=[
            "The actual output lists interview competencies, each with a question and four anchors (1 does not meet, 2 partly, 3 meets, 4 exceeds).",
            "Check that every anchor describes something an interviewer can observe in the answer (what the candidate names, explains or does), not an adjective such as 'good' or 'strong'.",
            "Check that the four levels of each competency are clearly different, so two interviewers would give the same score to the same answer.",
            "Check that the questions are specific to the project in the input (named systems, standards or constraints), not generic.",
            "Give a low score if anchors are vague, overlap, or questions are generic; a high score only if nearly all competencies meet all three checks.",
        ],
        evaluation_params=[SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT],
        model=ClaudeCLIJudge(model),
        threshold=0.7,
        async_mode=False,
    )


def scorecard_sample(run: dict, per_role: int = 2) -> str:
    out = []
    for sc in run["scorecards_raw"]:
        out.append(f"ROLE {sc['role_family']}")
        for c in sc.get("competencies", [])[:per_role]:
            a = c.get("anchors", {})
            out.append(f"- {c.get('name')}\n  Q: {c.get('question')}\n  1: {a.get('one')}\n  2: {a.get('two')}\n  3: {a.get('three')}\n  4: {a.get('four')}")
    return "\n".join(out)


DETERMINISTIC = [StatusCorrect, RequiredRolesFound, HiddenSpecialistsFound, DecoysNotStaffed,
                 CompetencyCoverage, NumbersAddUp, EffortNearEstimate, OpenQuestionsCovered, NoInventedStack]
