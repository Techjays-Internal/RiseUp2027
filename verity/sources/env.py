"""Where the agent's tools get their data: a fixture (evals) or the live world (real runs)."""
import json
import re
from pathlib import Path
from typing import Protocol

from verity.sources import active, deep_research, passive, research

UNKNOWN = "I don't know."


class CompanyEnv(Protocol):
    company: dict
    def email(self, domain: str) -> str: ...
    def tls(self, domain: str) -> str: ...
    def headers(self, domain: str) -> str: ...
    def search_documents(self, query: str) -> list[tuple[str, str]]: ...
    def ask_owner(self, question: str) -> str: ...


# Words too generic to show that a passage is about a specific control.
STOPWORDS = {"security", "policy", "policies", "process", "plan", "staff", "company", "management", "system",
             "systems", "data", "the", "and", "for", "our", "are", "with", "all", "any", "have", "does", "documented"}


STOP_STEMS = {w[:4] for w in STOPWORDS}  # filter at the same granularity we match on


def _words(text: str) -> set[str]:
    """Word stems as 4-letter prefixes, so backup/backups and restore/restores match.
    ponytail: crude stemming; use a real stemmer or BM25 if ranking quality becomes a measured problem."""
    return {w[:4] for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2 and w[:4] not in STOP_STEMS}


# Words a policy may use for the same control, one group per weakness area (bounded by the taxonomy).
SYNONYMS = [
    {"patch", "patching", "update", "updates", "upgrade"},
    {"mfa", "multi", "factor", "2fa", "authentication", "authenticator"},
    {"inventory", "asset", "assets", "devices"},
    {"backup", "backups", "restore", "restores", "recovery"},
    {"incident", "breach", "response", "emergency"},
    {"training", "awareness", "phishing", "education"},
    {"admin", "administrator", "administrators", "privileged"},
]


def _expand(query: str) -> set[str]:
    words = set(re.findall(r"[a-z0-9]+", query.lower()))
    for group in SYNONYMS:
        if words & group:
            words |= group
    return _words(" ".join(words))


# When no paragraph matches the query's words, all documents together are shown whole if they are this short.
# Both limits apply to all documents combined, so a long file (or one with no blank lines) never floods the context.
FALLBACK_PARAS = 15
FALLBACK_CHARS = 6000


def _search(documents: list[dict], query: str, k: int = 3) -> list[tuple[str, str]]:
    """Paragraph-level keyword overlap with domain synonyms. When nothing matches and the documents are short, return
    every paragraph: a policy can say the same thing in words no keyword list predicts ("fixes are installed ad hoc"
    for patching), and the model can read a few short paragraphs (limits above). Week 3 fix for acme-20/21, see EVALS.md.
    ponytail: swap for BM25/embeddings if docs grow past a few pages."""
    q = _expand(query)
    scored, paras = [], []
    for doc in documents:
        for i, para in enumerate(p.strip() for p in doc["text"].split("\n\n") if p.strip()):
            paras.append((f"{doc['name']} §{i + 1}", para))
            score = len(q & _words(para))
            if score:
                scored.append((score, f"{doc['name']} §{i + 1}", para))
    if not scored and len(paras) <= FALLBACK_PARAS and sum(len(p) for _, p in paras) <= FALLBACK_CHARS:
        return [(f"{title}, no keyword match: whole short document shown", para) for title, para in paras]
    scored.sort(key=lambda s: -s[0])
    return [(title, para) for _, title, para in scored[:k]]


class FixtureEnv:
    def __init__(self, case: dict):
        self.case = case
        self.company = case["company"]

    @classmethod
    def load(cls, case_dir: str | Path) -> "FixtureEnv":
        return cls(json.loads((Path(case_dir) / "case.json").read_text()))

    def _own(self, domain: str) -> bool:
        return domain.strip().lower() == self.company["domain"]

    def email(self, domain):
        return passive.format_email(self.case["checks"]["email"]) if self._own(domain) else _not_owned(domain)

    def tls(self, domain):
        return passive.format_tls(self.case["checks"]["tls"]) if self._own(domain) else _not_owned(domain)

    def headers(self, domain):
        return passive.format_headers(self.case["checks"]["headers"]) if self._own(domain) else _not_owned(domain)

    def search_documents(self, query):
        return _search(self.case.get("documents", []), query)

    def ask_owner(self, question):
        q = question.lower()
        for a in self.case.get("owner_answers", []):
            if any(k in q for k in a["keywords"]):
                return a["answer"]
        return UNKNOWN

    def research(self, query):
        if "research" not in self.case:
            return None  # research not configured for this case
        q = _expand(query)
        hits = [r for r in self.case["research"] if q & _words(r["title"] + " " + r["snippet"])]
        return sorted(hits, key=lambda r: -len(q & _words(r["title"] + " " + r["snippet"])))[:5]

    def breaches(self, domain):
        return self.case.get("breaches", []) if self._own(domain) else _not_owned(domain)

    def deep_research(self, is_relevant):
        """Offline stand-in for evals: every planted research result is a 'page', its snippet the passage."""
        if "research" not in self.case:
            return deep_research.Research(error="research not configured for this case")
        rows = self.case["research"]
        kept = [r for r in rows if is_relevant(r)]
        return deep_research.Research(
            passages=[deep_research.Passage(r["url"], r["title"], "incident", r["snippet"]) for r in kept],
            queries=["(fixture)"], pages_read=[r["url"] for r in kept], dropped_results=len(rows) - len(kept))

    def confirm_ownership(self, domain):
        return self._own(domain) and bool(self.case.get("owner_confirms_ownership", False))

    def exposure(self, domain):
        if not self._own(domain):
            return _not_owned(domain)
        out = passive.format_exposure(self.case["checks"].get("exposure", {"error": "no exposure data"}))
        probes = self.case["checks"].get("probes")  # planted probe lines, as active.run would print them
        return out + ("\n" + "\n".join(probes) if probes and not out.startswith(passive.NOT_ASSESSED) else "")


class LiveEnv:
    """Real passive checks on the company's own domain; documents from a folder; owner answers from stdin."""

    def __init__(self, company: dict, docs_dir: str | None = None, ask=input, progress=None):
        self.company = company
        self._progress = progress or (lambda text: None)  # live sub-steps of deep research
        self._docs = [{"name": p.name, "text": p.read_text(errors="replace")}
                      for p in sorted(Path(docs_dir).glob("*")) if p.suffix in {".md", ".txt"}] if docs_dir else []
        self._ask = ask

    def _own(self, domain: str) -> str | None:
        """The normalized domain if it is the company's own, else None."""
        d = passive.normalize_domain(domain)
        return d if d and d == passive.normalize_domain(self.company["domain"]) else None

    def _check(self, domain: str, check, fmt) -> str:
        d = self._own(domain)
        return fmt(check(d)) if d else _not_owned(domain)  # the normalized value is both checked and used

    def email(self, domain):
        return self._check(domain, passive.email_check, passive.format_email)

    def tls(self, domain):
        return self._check(domain, passive.tls_check, passive.format_tls)

    def headers(self, domain):
        return self._check(domain, passive.headers_check, passive.format_headers)

    def search_documents(self, query):
        return _search(self._docs, query)

    def ask_owner(self, question):
        answer = self._ask(f"\n[Verity asks] {question}\n> ").strip()
        return answer or UNKNOWN

    def research(self, query):
        return research.search(query)

    def deep_research(self, is_relevant):
        return deep_research.run(self.company, is_relevant, self._progress)

    def breaches(self, domain):
        d = self._own(domain)
        return research.breach_lookup(d) if d else _not_owned(domain)

    def confirm_ownership(self, domain):
        d = self._own(domain)
        if not d:
            return False
        answer = self._ask(f"\n[Verity asks permission] Run ACTIVE checks on {d} (secret-file downloads, SQL injection / "
                           "XSS / traversal probes, common-port scan)? Only say yes if you own this domain. (yes/no)\n> ")
        return answer.strip().lower() in {"y", "yes"}

    def exposure(self, domain):
        out = self._check(domain, passive.exposure_check, passive.format_exposure)
        if out.startswith(("ERROR", passive.NOT_ASSESSED)):
            return out
        return out + "\n" + "\n".join(active.run(passive.normalize_domain(domain)))


def _not_owned(domain: str) -> str:
    return "ERROR: that is not the company's domain under assessment; only the company's own domain may be checked."
