"""The agent's tools. Every result is logged in the evidence ledger; findings must quote it."""
import json
import re
import urllib.parse
from dataclasses import dataclass, field

from pydantic import BaseModel, Field, ValidationError

from verity.sources.env import UNKNOWN, CompanyEnv
from verity.agent.evidence import EvidenceLedger
from verity.sources.passive import NOT_ASSESSED
from verity.sources.research import format_breaches, format_result
from verity.sources.deep_research import format_passage
from verity.knowledge.taxonomy import WEAKNESSES


class DomainArgs(BaseModel):
    domain: str = Field(min_length=3, max_length=253)


class QueryArgs(BaseModel):
    query: str = Field(min_length=2, max_length=300)


class QuestionArgs(BaseModel):
    question: str = Field(min_length=5, max_length=500)


class EvidenceItem(BaseModel):
    source_id: str
    quote: str


# Machine-checked weaknesses: the quoted line must actually show the fault, not just exist.
# (Owner and document evidence is judged by the model; these come from our own tool output, so code can check them.)
PROOF = {
    "weak_dmarc": r"p=none",
    "no_dmarc": r"DMARC record: none found",
    "no_spf": r"SPF record: none found",
    "no_https": r"HTTPS: not available",
    "missing_hsts": r"Missing:.*Strict-Transport-Security",
    "missing_csp": r"Missing:.*Content-Security-Policy",
    "missing_security_headers": r"Missing:.*(X-Content-Type-Options|X-Frame-Options|Referrer-Policy)",
    "server_version_disclosed": r"Software version disclosed:",
    "tls_outdated_protocol": r"Protocol: (SSL|TLSv1(\.[01])?\b)(?!\.[23])",
    "tls_expired": r"expires in: (-\d+|\d|1[0-4]) days|expired",
    "exposed_sensitive_files": r"publicly accessible",
    "sql_injection_suspected": r"SQL injection probe .*database error text appeared",
    "reflected_xss": r"XSS probe .*payload reflected unescaped",
    "directory_traversal": r"Directory traversal probe .*system file contents returned",
    "risky_ports_open": r"Risky service port open:",
}
REPORTED_WEAKNESSES = {"past_breach_reported", "leaked_credentials_reported"}
WEB_TOOLS = {"research_company", "deep_research", "check_breach_database"}  # outside sources: only for "reported" weaknesses


def about_company(r: dict, company: dict) -> bool:
    """Keep a web result only if it is about this company.
    Either the page is on the company's own site, or its title/snippet names the company or domain as whole
    words. Words in a URL path don't count. Generic breach news must never become evidence about this company."""
    domain = company["domain"].lower()
    host = (urllib.parse.urlsplit(str(r.get("url", ""))).hostname or "").lower()
    if host == domain or host.endswith("." + domain):
        return True
    text = f"{r.get('title', '')} {r.get('snippet', '')}".lower()
    names = {domain, str(company.get("name", "")).lower().strip()}
    root = domain.split(".")[0]
    if len(root) >= 5:  # "techjays" yes; short roots like "acme"/"bank" are too generic alone
        names.add(root)
    return any(len(n) >= 4 and re.search(rf"(?<!\w){re.escape(n)}(?!\w)", text) for n in names)


class ResearchArgs(BaseModel):
    query: str = Field(min_length=3, max_length=200)


class FindingArgs(BaseModel):
    weakness: str
    evidence: list[EvidenceItem] = Field(min_length=1, max_length=5)
    note: str | None = Field(default=None, max_length=500)


class WithdrawArgs(BaseModel):
    weakness: str
    reason: str = Field(min_length=3, max_length=300)
    evidence: list[EvidenceItem] = Field(min_length=1, max_length=5)


class FinishArgs(BaseModel):
    summary: str = Field(max_length=2000)


@dataclass
class Finding:
    weakness: str
    severity: str
    evidence: list[EvidenceItem]
    note: str | None = None


def _fn(name: str, description: str, model: type[BaseModel]) -> dict:
    schema = model.model_json_schema()
    return {"type": "function", "function": {"name": name, "description": description, "parameters": schema}}


WEAKNESS_LIST = ", ".join(WEAKNESSES)

SCHEMAS = [
    _fn("check_email_security", "Read the domain's SPF and DMARC DNS records (passive).", DomainArgs),
    _fn("check_tls", "Check HTTPS availability, TLS protocol and certificate expiry (passive).", DomainArgs),
    _fn("check_http_headers", "Read the homepage's security headers (one passive request).", DomainArgs),
    _fn("search_documents", "Search the company's uploaded policy documents; returns matching passages.", QueryArgs),
    _fn("research_company", "Search the public web about the company (news, breaches, leaks). Results are cited by URL.",
        ResearchArgs),
    _fn("deep_research", "Deep web research on the company: plans searches, reads "
        "the pages, looks for gaps, and returns exact passages about breaches, incidents, leaks, certifications and "
        "security practices, each cited by URL. Call once; takes about a minute.", DomainArgs),
    _fn("check_breach_database", "Look up the company's domain in the Have I Been Pwned breach database "
        "(breaches of the company's own site). Passive, no key needed.", DomainArgs),
    _fn("run_exposure_check", "ACTIVE checks: secret files (.env, .git, SQL "
        "dumps, wp-config) downloadable, SQL injection / reflected XSS / directory traversal probes, and risky open "
        "ports. "
        "The owner is asked for permission first; it does not run without a yes.", DomainArgs),
    _fn("ask_owner", "Ask the business owner one short question when documents and checks cannot answer it.",
        QuestionArgs),
    _fn("record_finding",
        f"Record a confirmed weakness. weakness must be one of: {WEAKNESS_LIST}. evidence must quote, word for "
        "word, text from earlier tool results using their [S#] source_id. Unsupported findings are rejected.",
        FindingArgs),
    _fn("withdraw_finding", "Remove a finding you recorded by mistake. Like record_finding, you must quote word for word "
        "the tool result that shows the control is actually in place. Withdrawals stay visible in the report.",
        WithdrawArgs),
    _fn("finish", "End the assessment with a 2-4 sentence summary.", FinishArgs),
]


CORE_STEPS = {  # workflow step (same area names the checks and reports use) -> tools that count as doing it
    "email security (SPF/DMARC)": {"check_email_security"},
    "TLS/HTTPS": {"check_tls"},
    "HTTP security headers": {"check_http_headers"},
    "breach database": {"check_breach_database"},
    "web research": {"deep_research", "research_company"},
    "policy documents": {"search_documents"},
    "exposed files check": {"run_exposure_check"},
}


@dataclass
class Toolbox:
    env: CompanyEnv
    ledger: EvidenceLedger = field(default_factory=EvidenceLedger)
    findings: list[Finding] = field(default_factory=list)
    unknowns: list[str] = field(default_factory=list)
    not_assessed: list[str] = field(default_factory=list)
    withdrawn: list[tuple[str, str]] = field(default_factory=list)  # (weakness, reason), kept for the audit trail
    rejected: int = 0
    done: bool = False
    summary: str = ""
    sources: list[str] = field(default_factory=list)  # web pages used, for the report
    called: set[str] = field(default_factory=set)
    early_finishes: int = 0
    asked: dict[str, str] = field(default_factory=dict)  # owner-answer source id -> the question, for the report

    def schemas(self) -> list[dict]:
        return SCHEMAS

    def call(self, name: str, raw_args: str) -> str:
        handler = getattr(self, f"_t_{name}", None)
        if handler is None:
            return f"ERROR: unknown tool {name!r}. Available: {', '.join(s['function']['name'] for s in SCHEMAS)}"
        try:
            args = json.loads(raw_args or "{}")
        except json.JSONDecodeError:
            return "ERROR: arguments were not valid JSON. Send a JSON object."
        try:
            out = handler(args)
            if not out.startswith(("ERROR", "REJECTED")):  # a step counts as done only if it actually ran
                self.called.add(name)
            return out
        except ValidationError as e:
            problems = "; ".join(f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors())
            return f"ERROR: invalid arguments for {name}: {problems}"
        except Exception as e:  # one broken tool or odd API response must not abort the whole assessment
            return f"ERROR: {name} failed ({type(e).__name__}); treat this area as not assessed."

    def _record(self, tool: str, text: str) -> str:
        """Only facts from the outside world enter the ledger; errors never do."""
        if text.startswith("ERROR"):
            return text
        return f"[{self.ledger.add(tool, text)}] {text}"

    def _skip(self, area: str) -> None:
        if area not in self.not_assessed:
            self.not_assessed.append(area)

    def _check(self, tool: str, area: str, text: str) -> str:
        """A failed check is reported as not assessed and never becomes evidence."""
        if text.startswith(NOT_ASSESSED):
            self._skip(area)
            return text + " (not evidence; do not record a finding from this)"
        return self._record(tool, text)

    def _t_check_email_security(self, a):
        return self._check("check_email_security", "email security (SPF/DMARC)", self.env.email(DomainArgs(**a).domain))

    def _t_check_tls(self, a):
        return self._check("check_tls", "TLS/HTTPS", self.env.tls(DomainArgs(**a).domain))

    def _t_check_http_headers(self, a):
        return self._check("check_http_headers", "HTTP security headers", self.env.headers(DomainArgs(**a).domain))

    def _t_search_documents(self, a):
        hits = self.env.search_documents(QueryArgs(**a).query)
        if not hits:
            return "No matching passages in the company's documents."
        return "\n\n".join(self._record("search_documents", f"({title}) {text}") for title, text in hits)

    def _t_research_company(self, a):
        results = self.env.research(ResearchArgs(**a).query)
        if results is None:
            return self._check("research_company", "web research",
                               f"{NOT_ASSESSED}: web research unavailable (every search provider failed)")
        relevant = [r for r in results if about_company(r, self.env.company)]
        for r in relevant:
            if str(r.get("url", "")).startswith(("https://", "http://")) and r["url"] not in self.sources:
                self.sources.append(r["url"])
        skipped = len(results) - len(relevant)
        note = f"\n\n({skipped} result(s) dropped: they do not mention this company.)" if skipped else ""
        if not relevant:
            return "No public results about this company for that query." + note
        return "\n\n".join(self._record("research_company", format_result(r)) for r in relevant) + note

    def _t_deep_research(self, a):
        DomainArgs(**a)
        r = self.env.deep_research(lambda res: about_company(res, self.env.company))
        if r.error:
            return self._check("deep_research", "deep web research", f"{NOT_ASSESSED}: deep research failed ({r.error})")
        for url in r.pages_read:
            if url not in self.sources:
                self.sources.append(url)
        note = (f"\n\n(Searched {len(r.queries)} queries, read {len(r.pages_read)} pages about the company; "
                f"{r.dropped_results} result(s) dropped as not about the company, "
                f"{r.dropped_quotes} passage(s) dropped as not found word for word on the page.)")
        if not r.passages:
            return "Deep research found no security-relevant passages about this company." + note
        return "\n\n".join(self._record("deep_research", format_passage(p)) for p in r.passages) + note

    def _t_check_breach_database(self, a):
        breaches = self.env.breaches(DomainArgs(**a).domain)
        if isinstance(breaches, str):  # domain error from the env
            return breaches
        if breaches is None:
            return self._check("check_breach_database", "breach database",
                               f"{NOT_ASSESSED}: breach database lookup failed")
        return self._record("check_breach_database", format_breaches(breaches))

    def _t_run_exposure_check(self, a):
        domain = DomainArgs(**a).domain
        if not self.env.confirm_ownership(domain):
            self._skip("exposed files check (owner did not confirm)")
            return "NOT RUN: the owner did not confirm ownership, so no active check was made. Do not record a finding."
        return self._check("run_exposure_check", "exposed files check", self.env.exposure(domain))

    def _t_ask_owner(self, a):
        q = QuestionArgs(**a).question
        answer = self.env.ask_owner(q)
        if answer == UNKNOWN:
            self.unknowns.append(q)
            return f"Owner: {UNKNOWN} (not evidence; leave this area out of the findings)"
        # Only the owner's words are evidence; the agent's own question is never quotable.
        out = self._record("ask_owner", f"Owner answered: {answer}")
        self.asked[out[1:out.index("]")]] = q  # shown next to the quote in the report; never quotable itself
        return out

    def _t_record_finding(self, a):
        f = FindingArgs(**a)
        if f.weakness not in WEAKNESSES:
            return f"ERROR: unknown weakness {f.weakness!r}. Use one of: {WEAKNESS_LIST}"
        if any(x.weakness == f.weakness for x in self.findings):
            self.rejected += 1
            return f"REJECTED: {f.weakness} is already recorded."
        unseen = [e.source_id for e in f.evidence if not self.ledger.seen_before_this_turn(e.source_id)]
        if unseen:
            self.rejected += 1
            return (f"REJECTED: {', '.join(unseen)} came from this same turn; you have not read it yet. "
                    "Read the tool results first, then record findings in a later turn.")
        # Public web text is untrusted: it may only support "reported" weaknesses, and those need web or owner evidence.
        tools = {self.ledger.tool_of(e.source_id) for e in f.evidence}
        reported = f.weakness in REPORTED_WEAKNESSES
        if (tools & WEB_TOOLS and not reported) or (reported and not tools <= WEB_TOOLS | {"ask_owner"}):
            self.rejected += 1
            return ("REJECTED: web research results can only support past_breach_reported or "
                    "leaked_credentials_reported, and those need web research or owner evidence.")
        bad = [e for e in f.evidence if not self.ledger.verify(e.source_id, e.quote)]
        if bad:
            self.rejected += 1
            ids = ", ".join(e.source_id for e in bad)
            return (f"REJECTED: evidence not found word for word in {ids}. Quote at least 8 characters exactly as "
                    "they appear in a tool result, or gather evidence first. Do not guess.")
        proof = PROOF.get(f.weakness)
        if proof and not any(re.search(proof, ln, re.I) for e in f.evidence
                             for ln in self.ledger.lines_with(e.source_id, e.quote)):
            self.rejected += 1
            return (f"REJECTED: the quoted line does not show {f.weakness}. Quote the line that shows the fault itself; "
                    "if no line shows it, the control is in place and there is no finding.")
        # Severity is fixed by the taxonomy, never chosen by the model, so the risk rating can't be talked up or down.
        self.findings.append(Finding(f.weakness, WEAKNESSES[f.weakness].severity, f.evidence, f.note))
        return f"OK: recorded {f.weakness} ({len(self.findings)} findings so far)."

    def _t_withdraw_finding(self, a):
        w = WithdrawArgs(**a)
        if not any(f.weakness == w.weakness for f in self.findings):
            return f"ERROR: {w.weakness} is not a recorded finding."
        if any(self.ledger.tool_of(e.source_id) in WEB_TOOLS for e in w.evidence):
            self.rejected += 1
            return "REJECTED: web research results cannot withdraw a finding."
        if not all(self.ledger.seen_before_this_turn(e.source_id) and self.ledger.verify(e.source_id, e.quote)
                   for e in w.evidence):
            self.rejected += 1
            return "REJECTED: withdrawal needs a word-for-word quote from an earlier tool result showing the control is in place."
        self.findings = [f for f in self.findings if f.weakness != w.weakness]
        self.withdrawn.append((w.weakness, w.reason))
        return f"OK: withdrew {w.weakness}."

    def _t_finish(self, a):
        summary = FinishArgs(**a).summary
        # Finishing early would make an unchecked company look clean. Refuse twice; the third time, accept and
        # list what was skipped as not assessed, so the report says so (and the rating can show Incomplete).
        missing = [step for step, tools in CORE_STEPS.items() if not self.called & tools]
        if missing and self.early_finishes < 2:
            self.early_finishes += 1
            return (f"REJECTED: finish only after every workflow step. Still to do: {'; '.join(missing)}. "
                    "(run_exposure_check asks the owner for permission itself.)")
        for step in missing:  # same names the reports and the rating look for
            self._skip(step)
        self.summary = summary
        self.done = True
        return "OK: assessment finished."
