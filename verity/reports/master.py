"""The master report: one Markdown file for the owner, the IT lead and a reviewer.

Everything here is derived by code from PROVEN findings and the run's own record. No section is written by a model
except the summary the agent gave at `finish`. A section with no evidence says so. The rating is a formula, so the
same findings always give the same rating.
"""
import re
from collections import Counter
from datetime import datetime, timezone

from verity.agent.loop import RunResult
from verity.agent.tools import CORE_STEPS
from verity.knowledge.taxonomy import SEVERITIES, WEAKNESSES, WHY
from verity.sources.passive import clean

WEIGHT = {"critical": 10, "high": 5, "medium": 2, "low": 1}
CSF_FUNCTIONS = {"GV": "Govern", "ID": "Identify", "PR": "Protect", "DE": "Detect", "RS": "Respond", "RC": "Recover"}
BASIC_HEADERS = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "SAMEORIGIN",
                 "Referrer-Policy": "strict-origin-when-cross-origin"}
WINDOW = {"critical": "0-30 days", "high": "0-30 days", "medium": "30-90 days", "low": "90+ days"}
AREAS = {  # control area -> (weakness keys, words that show an owner question was about it)
    "Email authentication": (["no_spf", "no_dmarc", "weak_dmarc"], []),
    "Website transport security": (["no_https", "tls_expired", "tls_outdated_protocol", "missing_hsts", "missing_csp",
                                    "missing_security_headers", "server_version_disclosed"], []),
    "Exposed files": (["exposed_sensitive_files", "directory_traversal"], []),
    "Application and network": (["sql_injection_suspected", "reflected_xss", "risky_ports_open"], []),
    "Identity and access": (["no_mfa", "shared_admin_accounts"], ["mfa", "multi-factor", "admin"]),
    "Backup and recovery": (["no_backup_testing"], ["backup", "restore"]),
    "Incident response": (["no_incident_response_plan"], ["incident"]),
    "Public record": (["past_breach_reported", "leaked_credentials_reported"], []),
    "Awareness training": (["no_security_training"], ["training", "awareness"]),
    "Patching": (["no_patch_process"], ["patch", "update"]),
    "Asset inventory": (["no_asset_inventory"], ["inventory", "asset", "device"]),
    "Vendor risk": (["no_vendor_risk_process"], ["vendor", "supplier"]),
}
AREA_STEPS = {  # control area -> core steps whose failure leaves it unchecked (names from tools.CORE_STEPS)
    "Email authentication": ["email security"], "Website transport security": ["TLS", "HTTP security headers"],
    "Exposed files": ["exposed files"], "Application and network": ["exposed files"],
    "Public record": ["breach database", "web research"],
}
DEPENDENCIES = [  # (weakness that triggers it, advice)
    ("exposed_sensitive_files", "Rotate every secret in an exposed file before anything else."),
    ("leaked_credentials_reported", "Reset the affected passwords before anything else."),
    ("no_mfa", "Turn on MFA before tightening email policy (DMARC), to avoid lockouts."),
    ("no_backup_testing", "Test a restore before relying on backups in the incident plan."),
]


def risk_rating(findings, unknowns=(), not_assessed=(), finished: bool = True) -> str:
    """Worst finding sets a floor; many small findings raise it. With no serious finding and too many gaps
    in what we could check, say Incomplete instead of a reassuring Low."""
    sev = {f.severity for f in findings}
    score = sum(WEIGHT[f.severity] for f in findings)
    if "critical" in sev or score >= 20:
        return "Critical"
    if "high" in sev or score >= 10:
        return "High"
    if "medium" in sev or score >= 4:
        return "Medium"
    if not finished or len(unknowns) + len(not_assessed) >= 4:
        return "Incomplete"
    return "Low"


def _area_of(weakness: str) -> str:
    return next(a for a, (keys, _) in AREAS.items() if weakness in keys)


def _status(area: str, r: RunResult) -> str:
    """Never say "no gap" for an area nobody looked at: policy areas need a document passage or an owner answer."""
    keys, words = AREAS[area]
    n = sum(f.weakness in keys for f in r.findings)
    if n:
        return f"**Gap proven** ({n})"
    if any(step in na for step in AREA_STEPS.get(area, []) for na in r.not_assessed):
        return "Not assessed"
    if not words:  # a technical area: one of the checks above covered it
        return "No gap found by the checks"
    if not r.evidence:  # a run that did not record its evidence (framework builds): cannot tell coverage
        return "Unknown (owner could not say)" if any(w in q.lower() for q in r.unknowns for w in words) \
            else "No gap proven (coverage not recorded)"
    if any(_mentions(sid, tool, text, words, r) for sid, (tool, text) in r.evidence.items()):
        return "Mentioned in documents or owner answers; no finding recorded (not verified, not a conclusion)"
    if any(w in q.lower() for q in r.unknowns for w in words):
        return "Unknown (owner could not say)"
    return "**Not covered** (no document or answer mentions it)"


def _mentions(sid: str, tool: str, text: str, words: list[str], r: RunResult) -> bool:
    """A document passage, or an owner answer to a question about this area, that contains one of the area's words
    (whole word starts only). A mention is not a verdict: a passage can say the control is missing."""
    if tool == "ask_owner":
        text = r.questions.get(sid, "")  # the owner's bare "yes" or "no" has no words; the question names the area
    elif tool != "search_documents":
        return False
    return any(re.search(rf"\b{re.escape(w)}", text, re.I) for w in words)


def describe(f) -> tuple[str, str]:
    """(title, fix) for a finding. The generic header advice names only the headers the evidence shows missing."""
    w = WEAKNESSES[f.weakness]
    if f.weakness == "missing_security_headers":
        listed = " ".join(m for e in f.evidence for m in re.findall(r"Missing:([^\n]*)", e.quote))  # the Missing line only
        missing = [h for h in BASIC_HEADERS if h.lower() in listed.lower()]
        if missing:
            return (f"Missing security headers: {', '.join(missing)}",
                    "Send " + ", ".join(f"{h}: {BASIC_HEADERS[h]}" for h in missing) + ".")
    return w.title, w.fix


def _drivers(fs, rating: str, r: RunResult) -> str:
    if fs:
        top = [f for f in fs if f.severity == fs[0].severity]
        return f"Driven by the {fs[0].severity}-severity finding(s): " + "; ".join(describe(f)[0] for f in top) + "."
    if rating == "Incomplete":
        return (f"No serious finding, but {len(r.unknowns)} open question(s) and {len(r.not_assessed)} area(s) "
                "not assessed, so it is not called low risk.")
    return "No finding was proven."


def _evidence(e, r: RunResult) -> str:
    asked = r.questions.get(e.source_id)
    ctx = f' (answering: "{clean(asked)}")' if asked else ""
    return f'- "{e.quote}" ({e.source_id}){ctx}'


def render(company: dict, r: RunResult) -> str:
    order = {s: i for i, s in enumerate(SEVERITIES)}
    fs = sorted(r.findings, key=lambda f: (order[f.severity], f.weakness))
    rating = risk_rating(fs, r.unknowns, r.not_assessed, r.stop_reason == "finished")
    counts = Counter(f.severity for f in fs)
    name = company.get("name", company["domain"])
    out = [f"# Security assessment: {name}", "",
           f"Domain: `{company['domain']}` · Assessed: {datetime.now(timezone.utc):%Y-%m-%d} · Run: `{r.run_id}`", ""]
    if r.stop_reason != "finished":
        out += [f"**WARNING: this run did not finish ({r.stop_reason}). Treat every section as incomplete.**", ""]

    out += ["## 1. Executive summary", "", f"**Overall risk: {rating}.** "
            + ("Proven findings: " + ", ".join(f"{counts[s]} {s}" for s in SEVERITIES if counts[s]) + "."
               if fs else "No weakness could be proven from the evidence collected."),
            _drivers(fs, rating, r),
            f"Open questions: {len(r.unknowns)} · Areas not assessed: {len(r.not_assessed)}.", ""]
    if r.summary:
        out += ["The agent's own summary (written by the model; the tables and findings below are what code checked):", "",
                "> " + r.summary.replace("\n", "\n> "), ""]
    out += ["**Top actions:**"] + [f"{i}. {describe(f)[1]} ({f.severity})" for i, f in enumerate(fs[:3], 1)] \
        if fs else ["No actions are required by proven findings. Answer the open questions below to firm this up."]
    out.append("")

    out += ["## 2. Control areas at a glance", "", "| Control area | Status |", "|---|---|"]
    out += [f"| {a} | {_status(a, r)} |" for a in AREAS]
    out.append("")

    out += ["## 3. Findings and evidence", ""]
    for i, f in enumerate(fs, 1):
        w, (title, fix) = WEAKNESSES[f.weakness], describe(f)
        out += [f"### F{i}. [{f.severity.upper()}] {title}", "",
                f"Area: {_area_of(f.weakness)} · NIST CSF 2.0: {w.csf} · Fix within: {WINDOW[f.severity]}", "",
                f"**Why it matters:** {WHY[f.weakness]}", "",
                "Evidence, quoted word for word from what the tools returned:"]
        out += [_evidence(e, r) for e in f.evidence]
        if f.note:
            out.append(f"- Note: {f.note}")
        out += ["", f"**Fix:** {fix}", ""]
    if not fs:
        out += ["None proven.", ""]

    out += ["## 4. Recommendations and roadmap", ""]
    if fs:
        out += ["| # | Action | Severity | Do within | NIST CSF |", "|---|---|---|---|---|"]
        out += [f"| {i} | {describe(f)[1]} | {f.severity} | {WINDOW[f.severity]} | {WEAKNESSES[f.weakness].csf} |"
                for i, f in enumerate(fs, 1)]
        out.append("")
        for window in dict.fromkeys(WINDOW.values()):
            items = [describe(f)[0] for f in fs if WINDOW[f.severity] == window]
            out.append(f"- **{window}:** " + ("; ".join(items) or "nothing scheduled"))
        order_notes = [advice for key, advice in DEPENDENCIES if any(f.weakness == key for f in fs)]
        if order_notes:
            out += ["", "**Order matters:**"] + [f"- {n}" for n in order_notes]
        out += ["", "Re-run this assessment after the 0-30 day items are fixed; the target is zero critical or high findings."]
    else:
        out.append("Nothing to schedule. Re-run when the company changes (new domain, new vendor, new staff).")
    out.append("")

    out += ["## 5. What was checked", "", "| Step | Result |", "|---|---|"]
    out += [f"| {step} | {'Not assessed' if any(step in na for na in r.not_assessed) else 'Done'} |" for step in CORE_STEPS]
    out.append("")
    if any("web research" in na for na in r.not_assessed):
        out.append("Web research did not run, so the public record is not assessed.")
    else:
        out += [f"{len(r.sources)} public web page(s) were read about the company:"] + [f"- `{clean(u)}`" for u in r.sources[:10]]
    out.append("")

    out += ["## 6. Open questions and not assessed", ""]
    out += (["**Please confirm (the owner did not know, so nothing was assumed):**"] + [f"- {q}" for q in r.unknowns]
            if r.unknowns else ["No open questions."])
    out += ["", "**Not assessed (a check failed or was not allowed, so the status is unknown):**"]
    out += [f"- {x}" for x in r.not_assessed] or ["- None."]
    uncovered = [a for a in AREAS if _status(a, r).startswith("**Not covered")]
    if uncovered:
        out += ["", "**Not covered (no document and no owner answer mentions these, so nothing is known):**"]
        out += [f"- {a}" for a in uncovered]
    out.append("")

    by_fn = Counter(WEAKNESSES[f.weakness].csf.split(".")[0] for f in fs)
    out += ["## 7. NIST CSF 2.0 posture", "", "| Function | Proven gaps |", "|---|---|"]
    out += [f"| {n} ({c}) | {by_fn.get(c, 0)} |" for c, n in CSF_FUNCTIONS.items()]
    out.append("")

    out += ["## 8. Method and limits", "",
            "- A finding is recorded only if it quotes, word for word, something a tool returned earlier in the same run. "
            "Code rejects anything else. For 15 weakness types the quoted line must also show the fault itself.",
            "- Severity comes from a fixed list, not from the model. Rating: 10 points per critical, 5 per high, 2 per "
            "medium, 1 per low. Any critical finding is Critical, any high is High, any medium is Medium; 20 points is "
            "Critical, 10 is High, 4 is Medium. With none of those and 4 or more open questions or unchecked areas, "
            "the rating is Incomplete: a company is never called low-risk when we could not look.",
            "- Without the owner's yes, checks only read public information (DNS, TLS, headers, public web pages).",
            "- \"No gap proven\" is not a guarantee that none exists. It means no evidence of one was found.", ""]

    out += ["## Appendix: this run", "",
            f"- Stop: {r.stop_reason} · steps: {r.steps} · findings the evidence gate rejected: {r.rejected}",
            f"- Tokens: {r.prompt_tokens} in / {r.completion_tokens} out · time: {r.latency_ms / 1000:.1f}s",
            f"- Trace: `{r.trace_path}`"]
    if r.withdrawn:
        out += ["- Withdrawn during review: " + "; ".join(f"{WEAKNESSES[w].title} ({why})" for w, why in r.withdrawn)]
    if r.evidence:
        out += ["", "## Appendix: evidence collected", "",
                "Everything the tools returned in this run, as the agent saw it. Findings may quote only from here.", ""]
        shown: dict[str, str] = {}
        for sid, (tool, text) in r.evidence.items():
            if text in shown:
                out += [f"**{sid}** · `{tool}`: same text as {shown[text]}", ""]
                continue
            shown[text] = sid
            body = text.replace("```", "` ` `")  # a fence inside the text must not close ours
            out += [f"**{sid}** · `{tool}`", "", "```text", body[:1500] + (" ..." if len(body) > 1500 else ""), "```", ""]
    return "\n".join(out) + "\n"
