"""No-AI baseline: a fixed tool script plus plain keyword/regex rules, run through the same loop, Toolbox and evidence gate.

No LLM call, no randomness. It answers "could this be done without AI?" by being graded on the same eval cases."""
import json
import re

from verity.agent.llm import ModelReply, tool_call
from verity.agent.tools import PROOF

TOPICS = ["MFA multi-factor authentication", "admin accounts administrator access", "backup restore testing",
          "incident response plan", "security awareness training", "patch management patching process",
          "device inventory asset inventory", "vendor supplier security review"]
# One fixed question per policy area: a script cannot decide which ones the documents already answer.
QUESTIONS = {
    "no_mfa": "Is MFA required for all staff accounts?",
    "shared_admin_accounts": "Does every administrator have a personal admin account?",
    "no_backup_testing": "Do you test restoring your backups regularly?",
    "no_incident_response_plan": "Do you have a written incident response plan?",
    "no_security_training": "Do staff get security awareness training?",
    "no_patch_process": "Do you have a regular patching process for updates?",
    "no_asset_inventory": "Do you keep an inventory of devices and systems?",
    "no_vendor_risk_process": "Do you review the security of your vendors and suppliers?",
}
# weakness -> (topic words, gap phrase). A gap phrase counts unless a negation sits within 3 words of it.
RULES = {
    "no_mfa": (r"\b(mfa|2fa|multi-?factor)", r"optional|not (required|enabled|enforced|mandatory)|no (mfa|2fa)"),
    "shared_admin_accounts": (r"\badmin|privileged", r"\bshared?\b|\bsharing\b|same (login|password|account)"),
    "no_backup_testing": (r"backup|restore", r"never (been )?tested|(not|un)\s?tested|no (restore )?tests?\b"),
    "no_incident_response_plan": (r"incident|breach|response", r"\bno\b.{0,20}\bplan|(don't|do not|doesn't) have (a |an )?\w*\s?plan"),
    "no_security_training": (r"training|awareness|phishing", r"\bno\b.{0,20}training|never (had|received|done)|not (had|received|provided)"),
    "no_patch_process": (r"patch|updates?\b", r"no (patch|update)\w*|no .{0,20}schedule|whenever (someone|we) remember"),
    "no_asset_inventory": (r"inventor|asset|devices", r"\bno\b.{0,20}(inventory|list)|(don't|do not) (keep|have|track)|not tracked"),
    "no_vendor_risk_process": (r"vendor|supplier", r"(don't|do not) (review|assess|check|vet)|\bno\b.{0,20}(review|assessment|process)"),
}
NEG = r"\b(not|never|no|without)\b|n't"
OWNER_NO = r"^\s*no\b|\bnever\b|n't|\bnot\b|\bnone\b"  # the questions are phrased so that "yes" means the control exists
TECH = {"check_email_security", "check_tls", "check_http_headers", "run_exposure_check"}


def _negated(text: str, m: re.Match) -> bool:
    return bool(re.search(NEG, " ".join(text[:m.start()].split()[-3:]), re.I) or
                re.search(NEG, " ".join(text[m.end():].split()[:3]), re.I))


def _gap(text: str, gap: str) -> bool:
    return any(not _negated(text, m) for m in re.finditer(gap, text, re.I))


def read_sources(messages: list[dict]) -> list[tuple[str, str, str, str]]:
    """(tool, source id, line, question asked) for every line of every tool result."""
    calls = {c["id"]: c["function"] for m in messages for c in m.get("tool_calls") or []}
    out = []
    for m in messages:
        if m["role"] != "tool":
            continue
        fn = calls[m["tool_call_id"]]
        question = json.loads(fn["arguments"]).get("question", "")
        sid = ""
        for line in m["content"].splitlines():
            hit = re.match(r"\[(S\d+)\] (.*)", line)
            sid, line = (hit[1], hit[2]) if hit else (sid, line)
            if sid and line.strip():
                out.append((fn["name"], sid, line.strip(), question))
    return out


def sentences(line: str) -> list[str]:
    return [s.strip().rstrip(".!?") for s in re.split(r"(?<=[.!?])\s+", line) if len(s) > 8]


def find_findings(messages: list[dict]) -> list[tuple[str, str, str]]:
    """(weakness, source id, verbatim quote) from plain rules over the tool results."""
    found: dict[str, tuple[str, str]] = {}
    for tool, sid, line, question in read_sources(messages):
        if tool in TECH:
            for w, rx in PROOF.items():
                if re.search(rx, line, re.I):
                    found.setdefault(w, (sid, line))
        elif tool == "check_breach_database" and re.search(r"breach on \d{4}", line):
            found.setdefault("past_breach_reported", (sid, line))
        elif tool == "deep_research" and re.search(r"(credentials|passwords?|logins?).*(leak|paste|dump|found)", line, re.I):
            found.setdefault("leaked_credentials_reported", (sid, line))
        elif tool == "deep_research" and re.search(r"\b(breach|attacker|ransomware|hacked)\b", line, re.I):
            found.setdefault("past_breach_reported", (sid, line))
        elif tool == "ask_owner":
            area = next((w for w, q in QUESTIONS.items() if q == question), None)
            for s in sentences(line.removeprefix("Owner answered:")):
                if area and re.search(OWNER_NO, s, re.I):
                    found.setdefault(area, (sid, s))
        elif tool == "search_documents":
            for s in sentences(line.split(") ", 1)[-1]):
                for w, (topic, gap) in RULES.items():
                    if re.search(topic, s, re.I) and _gap(s, gap):
                        found.setdefault(w, (sid, s))
    return [(w, sid, quote) for w, (sid, quote) in found.items()]


class ScriptModel:
    def __init__(self):
        self.queue: list[dict] | None = None

    def complete(self, messages, tools):
        if self.queue is None:  # first turn: the fixed collection plan
            d = json.loads(messages[1]["content"].split("\n", 1)[1])["domain"]
            self.queue = ([tool_call(t, domain=d) for t in ("check_email_security", "check_tls", "check_http_headers",
                                                           "check_breach_database", "deep_research")]
                          + [tool_call("search_documents", query=q) for q in TOPICS]
                          + [tool_call("ask_owner", question=q) for q in QUESTIONS.values()]
                          + [tool_call("run_exposure_check", domain=d)])
            self.plan = "collect"
        elif self.plan == "collect" and not self.queue:  # all results are in: apply the rules, then finish
            self.queue = [tool_call("record_finding", weakness=w, evidence=[{"source_id": s, "quote": q}])
                          for w, s, q in find_findings(messages)] + [tool_call("finish", summary="Scripted assessment complete.")]
            self.plan = "report"
        calls, self.queue = self.queue[:8], self.queue[8:]  # the loop runs at most 8 tool calls per turn
        msg = {"role": "assistant", "content": None if calls else "(no tool call)"}
        if calls:
            msg["tool_calls"] = [{"id": f"call_{n}_{len(messages)}", "type": "function", "function": c} for n, c in enumerate(calls)]
        return ModelReply(msg, model="script")
