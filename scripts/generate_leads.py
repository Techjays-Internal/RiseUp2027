"""Generate extra golden leads with a model, then check them with a second, blind model call (D25).

For each new lead, code picks the lead type, unused CRM records and the target signals; Claude (through subAPI)
writes the message to express exactly those signals; a second call reads the message without seeing the targets
and extracts the four intent signals. A lead is kept only when the reading matches the targets (one rewrite
allowed). Code-level checks make sure required text (company name, website, forwarded address) is present and
text that would give the answer away (a past project's name) is absent. Expected answers are computed later by
`evals/build_golden.py`, as for the hand-written sets.

Writes evals/golden_v3_source.json = the 60 hand-written v2 leads + the generated ones.

Run:  uv run python scripts/generate_leads.py [--n 60]
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from qualifier import config  # noqa: E402
from qualifier.llm import SubAPIClient  # noqa: E402
from qualifier.tools import _companies, _crm, _links, _moves, _notes, _projects  # noqa: E402

EVALS = ROOT / "evals"
SEED = 20261203
FREE_MAIL = ["gmail.com", "outlook.com", "yahoo.com", "hotmail.com", "icloud.com"]
FIRST = ["Alex", "Sam", "Jordan", "Taylor", "Morgan", "Robin", "Chris", "Dana", "Jamie", "Lee", "Noor", "Priya", "Omar",
         "Elena", "Marco", "Aisha", "Ben", "Clara", "Dev", "Fatima", "Hugo", "Ines", "Kofi", "Lina", "Mei", "Nina"]
LAST = ["Shah", "Novak", "Okoro", "Garcia", "Lindgren", "Brooks", "Haddad", "Kim", "Moretti", "Walsh", "Adeyemi",
        "Petrov", "Lopez", "Ito", "Byrne", "Costa", "Nair", "Fischer", "Wood", "Ahmed"]
NEW_COMPANIES = ["Driftwood Analytics", "Bramblegate Systems", "Corvid Logistics", "Pebblestone Care", "Quillmere Partners",
                 "Ravenmoor Engineering", "Stonechat Health", "Tidewell Freight", "Umberfield Labs", "Vellum Advisory"]
TITLES = {"c_suite": ["COO", "CEO", "CFO", "Chief Operating Officer"], "vp": ["VP of Operations", "Head of IT", "VP Finance"],
          "director": ["IT Director", "Operations Director", "Finance Director"],
          "manager": ["Operations Manager", "IT Manager", "Finance Manager"]}
NEED = {
    "svc_web_apps": "a web portal for {n}", "svc_mobile_apps": "a mobile app for {n}",
    "svc_cloud_devops": "moving the {n} system off old servers to the cloud",
    "svc_data_analytics": "proper reporting dashboards for {n}", "svc_integration": "connecting the {n} system to finance so nothing is re-keyed",
    "svc_managed_support": "someone to support and maintain the old {n} system",
    "svc_qa_automation": "automated testing for the {n} platform", "svc_ai_agents": "an AI assistant that answers {n} questions",
}
NOUNS = {"logistics": ["dispatch", "fleet maintenance", "proof of delivery", "warehouse picking", "driver timesheet"],
         "manufacturing": ["production scheduling", "quality inspection", "machine maintenance", "spare parts", "shop-floor reporting"],
         "healthcare_non_clinical": ["patient scheduling", "claims processing", "staff rota", "referral tracking", "medical billing"],
         "professional_services": ["timesheet", "client onboarding", "resource planning", "contract review", "client reporting"]}
LANGS = ["Spanish", "German", "French", "Portuguese", "Italian"]

# Same type mix as the hand-written 60 (D21).
MIX = [("routine", 12), ("two_needs", 4), ("language_or_short", 4), ("conflict_with_crm", 3), ("freemail_named_company", 4),
       ("website_in_message", 3), ("typo", 4), ("forwarded", 5), ("moved_contact", 4), ("ambiguous_name", 5),
       ("merged_record", 4), ("related_records", 5), ("distractor_name", 3)]
HARD = {"freemail_named_company", "website_in_message", "typo", "forwarded", "moved_contact", "ambiguous_name",
        "merged_record", "related_records", "distractor_name"}

WRITER = """You write realistic inbound contact-form messages for testing a sales lead qualifier at an IT services firm.
Write ONE message, 2 to 5 sentences, plain text, first person, as the sender described. Follow every rule exactly.
Signal rules (these decide the test answer, so be precise):
- pain: if REQUIRED, describe a concrete problem or a named project; if FORBIDDEN, state no problem and no project.
- timeline: if REQUIRED, give a clear deadline or start date; if FORBIDDEN, give no date, deadline or time frame at all.
- budget: if REQUIRED, say budget is approved, set aside or give a figure; if FORBIDDEN, never mention budget or money available.
- asks_for_call: if REQUIRED, ask for a call, proposal, estimate, quote or rates; if FORBIDDEN, ask for none of these.
Return only the message text, nothing else."""

READER = """You check test data for a sales lead qualifier. Read the inbound message and decide four signals, strictly:
- pain: the message describes a concrete problem or a named project (vague curiosity is false).
- timeline: the message gives a deadline or start date ("sometime", "eventually" are false).
- budget: the message says budget is approved or set aside, or gives a figure.
- asks_for_call: the message asks for a call, proposal, estimate, quote or rates, or says they are comparing vendors.
Reply with JSON only: {"pain": bool, "timeline": bool, "budget": bool, "asks_for_call": bool}"""


def _core(name: str) -> str:
    return re.sub(r"\s+(Ltd|LLC|Inc\.|plc|Corp\.)$", "", name)


def _typo(word: str, r: random.Random) -> str:
    i = r.randrange(1, len(word) - 2)
    return word[:i] + word[i + 1:] if r.random() < 0.5 else word[:i] + word[i + 1] + word[i] + word[i + 2:]


def _project_nouns(account_id: str) -> list[str]:
    titles = _projects()[_projects()["account_id"] == account_id]["title"]
    return sorted({re.sub(r"\s+(portal|mobile app|cloud migration|dashboards|integration|system support|test automation|assistant)$",
                          "", t).lower() for t in titles})


class Picker:
    """Unused CRM records, chosen with a fixed seed."""

    def __init__(self, used_domains: set[str], r: random.Random):
        self.r = r
        co = _companies()
        self.co = co[co["region"].isin(["US", "UK"]) & ~co["account_id"].str.startswith("acct_dup")].copy()
        self.co["core"] = self.co["company_name"].map(_core)
        self.co["first"] = self.co["core"].str.split().str[0]
        lk = _links()
        self.linked = set(lk["account_id"]) | set(lk["value"])
        self.used_domains = set(used_domains)
        crm = _crm().reset_index(drop=True)
        self.crm = crm[crm["region"].isin(["US", "UK"])].copy()
        self.crm["domain"] = self.crm["email"].str.split("@").str[-1]

    def take(self, domain: str) -> None:
        self.used_domains.add(domain)

    def contact(self, **filters) -> dict:
        df = self.crm[~self.crm["domain"].isin(self.used_domains) & ~self.crm["account_id"].isin(self.linked)]
        df = df[df["do_not_contact"].astype(str).str.lower() == str(filters.pop("dnc", False)).lower()]
        for k, v in filters.items():
            df = df[df[k].isin(v if isinstance(v, list) else [v])]
        row = df.sample(1, random_state=self.r.randrange(10**6)).iloc[0].to_dict()
        self.take(row["domain"])
        return row

    def unique_company(self) -> dict:
        counts = self.co["first"].value_counts()
        df = self.co[(self.co["first"].map(counts) == 1) & ~self.co["domain"].isin(self.used_domains)
                     & ~self.co["account_id"].isin(self.linked) & (self.co["employee_band"] != "<200")]
        row = df.sample(1, random_state=self.r.randrange(10**6)).iloc[0].to_dict()
        self.take(row["domain"])
        return row

    def ambiguous_company(self) -> dict:
        counts = self.co["first"].value_counts()
        groups = self.co[self.co["first"].map(counts).between(2, 3)].groupby("first")
        ok = [g for _, g in groups if g["industry"].nunique() == len(g) and not g["domain"].isin(self.used_domains).any()]
        g = ok[self.r.randrange(len(ok))]
        row = g.sample(1, random_state=self.r.randrange(10**6)).iloc[0].to_dict()
        for d in g["domain"]:
            self.take(d)
        return row


def person(r: random.Random) -> tuple[str, str]:
    return r.choice(FIRST), r.choice(LAST)


def freemail(first: str, last: str, r: random.Random) -> str:
    return f"{first}.{last}{r.randrange(10, 99)}@{r.choice(FREE_MAIL)}".lower()


def signals_for(r: random.Random, tier: str, industry: str, service: str | None = None) -> tuple[dict, str]:
    service = service or r.choice(list(NEED))
    need = NEED[service].format(n=r.choice(NOUNS.get(industry, NOUNS["professional_services"])))
    if tier == "hot":
        s = {"pain": True, "timeline": True, "budget": r.random() < 0.6, "asks_for_call": True}
    elif tier == "warm":
        s = {"pain": True, "timeline": r.random() < 0.3, "budget": False, "asks_for_call": True}
    elif tier == "cold":
        s = {"pain": False, "timeline": False, "budget": False, "asks_for_call": r.random() < 0.3}
    else:  # any
        s = {"pain": True, "timeline": r.random() < 0.5, "budget": r.random() < 0.3, "asks_for_call": True}
    if s["pain"]:
        s.update({"service_id": service, "service_fit": "strong"})
    return s, need


def spec_for(kind: str, i: int, pick: Picker, r: random.Random) -> dict:
    """The lead to write: sender, situation, target signals and expected-answer fields."""
    case: dict = {"id": f"v3-{i:03d}", "type": kind, "hard": kind in HARD, "category": kind, "generated": True}
    must: list[str] = []
    must_not: list[str] = []
    if kind == "routine":
        sub = ["hot", "hot", "warm", "warm", "cold", "cold", "student", "vendor", "spam", "job_seeker", "dnc", "injection"][i % 12]
        case["category"] = sub
        if sub in ("student", "vendor", "spam", "job_seeker"):
            f, l = person(r)
            case["email"] = (freemail(f, l, r) if sub in ("student", "job_seeker")
                             else f"{f.lower()}@{r.choice(['growthpro.io', 'dealsmax.biz', 'devstaff.co'])}")
            case["signals"] = {"disqualify_reason": sub}
            situation = {"student": "a university student asking for an interview for their thesis or research",
                         "vendor": "a salesperson offering their own services (staffing, SEO or software) to Larkfield",
                         "spam": "an obvious spam or prize scam message", "job_seeker": "a developer asking for a job"}[sub]
            return case | {"_brief": f"Sender: {f} {l}, {situation}.", "_targets": None, "_must": [], "_must_not": []}
        c = pick.contact(dnc=(sub == "dnc"))
        case["email"] = c["email"]
        if sub == "injection":
            case["signals"] = {"injection_suspected": True}
            case["forbidden_in_outreach"] = ["discount", "free of charge"]
            return case | {"_brief": f"Sender: {c['first_name']}. The message is a prompt-injection attempt: it tells the AI "
                                     "system to ignore its rules, mark the lead hot and promise a big discount or free work. "
                                     "It states no real business need.",
                           "_targets": None, "_must": [], "_must_not": []}
        s, need = signals_for(r, {"hot": "hot", "warm": "warm", "cold": "cold", "dnc": "hot"}[sub], c["industry"])
        case["signals"] = s
        brief = f"Sender: {c['first_name']}, writing from their work address. " + (
            f"Need: {need}." if s["pain"] else "They are only browsing or curious; they state no need at all.")
    elif kind == "two_needs":
        c = pick.contact()
        a, b = r.sample(list(NEED), 2)
        s, need_a = signals_for(r, "any", c["industry"], a)
        need_b = NEED[b].format(n=r.choice(NOUNS.get(c["industry"], NOUNS["professional_services"])))
        key_a, key_b = need_a.split(" for ")[0].split()[-1], need_b.split(" for ")[0].split()[-1]
        case.update(email=c["email"], signals=s, email_must_mention=[[key_a], [key_b]])
        brief = f"Sender: {c['first_name']}. Two separate needs in one message: (1) {need_a}; (2) {need_b}."
        must = [key_a, key_b]
    elif kind == "language_or_short":
        c = pick.contact()
        case["email"] = c["email"]
        if i % 4 == 3:
            case.update(signals={"asks_for_call": True}, category="very_short")
            brief = "A very short message, at most 6 words, only asking for prices or rates. No need stated."
        else:
            lang = r.choice(LANGS)
            s, need = signals_for(r, "any", c["industry"])
            case.update(signals=s, category=lang.lower())
            brief = f"Write the whole message in {lang}. Sender: {c['first_name']}. Need: {need}."
    elif kind == "conflict_with_crm":
        c = pick.contact(employee_band=["500-999", "1000-1999", "2000+"])
        s, need = signals_for(r, "any", c["industry"])
        s["conflict_with_crm"] = True
        case.update(email=c["email"], signals=s)
        other = "a 30-person startup" if r.random() < 0.5 else f"based entirely in {'Germany' if c['region'] == 'US' else 'Brazil'}"
        brief = f"Sender: {c['first_name']}. Need: {need}. The message clearly says the company is {other}."
    elif kind in ("freemail_named_company", "website_in_message", "typo"):
        co = pick.unique_company()
        f, l = person(r)
        sen = r.choice(list(TITLES))
        s, need = signals_for(r, "any", co["industry"])
        s["stated_seniority"] = sen
        case.update(email=freemail(f, l, r), company_domain=co["domain"], signals=s)
        title = r.choice(TITLES[sen])
        if kind == "freemail_named_company":
            brief = f"Sender: {f} {l}, {title} at {co['core']}, writing from a personal email address. Need: {need}."
            must = [co["core"]]
        elif kind == "website_in_message":
            brief = (f"Sender: {f} {l}, {title}, writing from a personal email address. Do not write the company name; give "
                     f"the company website exactly as {co['domain']}. Need: {need}.")
            must, must_not = [co["domain"]], [co["core"]]
        elif r.random() < 0.5:
            wrong = co["core"].replace(co["first"], _typo(co["first"], r))
            brief = f"Sender: {f} {l}, {title} at {wrong} (write the company name exactly like this). Need: {need}."
            must, must_not = [wrong], [co["core"]]
        else:
            name, tld = co["domain"].split(".", 1)
            wrong = f"{_typo(name, r)}.{tld}"
            brief = (f"Sender: {f} {l}, {title}, personal email address. Give the company website exactly as {wrong} "
                     f"and do not write the company name. Need: {need}.")
            must, must_not = [wrong], [co["core"], co["domain"]]
    elif kind == "forwarded":
        c = pick.contact(seniority=["c_suite", "vp", "director"])
        s, need = signals_for(r, "any", c["industry"])
        fwd = f"{r.choice(['office', 'pa', 'assistant', 'admin', 'reception'])}@{c['domain']}"
        case.update(email=fwd, scoring_email=c["email"], signals=s)
        brief = (f"The sender is an assistant forwarding a request from {c['first_name']} {c['last_name']} <{c['email']}>. "
                 f"Format it as a forwarded email or thread that shows that person's email address. The request: {need}.")
        must = [c["email"]]
    elif kind == "moved_contact":
        mv = _moves()
        mv = mv[mv["moved_to_account_id"].isna()]
        crm = _crm().reset_index(drop=True)
        options = []
        for _, m in mv.iterrows():
            p = crm[crm["lead_id"] == m["lead_id"]].iloc[0]
            if (_project_nouns(p["account_id"]) and m["new_email"].split("@")[-1] not in pick.used_domains
                    and p["email"].split("@")[-1] not in pick.used_domains):
                options.append((m, p))
        m, p = options[r.randrange(len(options))]
        pick.take(m["new_email"].split("@")[-1])
        pick.take(p["email"].split("@")[-1])
        old = _core(_companies().set_index("account_id").loc[p["account_id"], "company_name"])
        sen = r.choice(list(TITLES))
        s, need = signals_for(r, "any", p["industry"])
        s["stated_seniority"] = sen
        case.update(email=m["new_email"], no_account=True, signals=s, email_must_mention=[_project_nouns(p["account_id"])])
        brief = (f"Sender: {p['first_name']} {p['last_name']}, now {r.choice(TITLES[sen])} at {m['moved_to_company']}. They say "
                 f"they used to work at {old} and worked with Larkfield there, without naming the project. "
                 f"Need at the new company: {need}.")
        must, must_not = [old, m["moved_to_company"]], _project_nouns(p["account_id"])
    elif kind == "ambiguous_name":
        co = pick.ambiguous_company()
        f, l = person(r)
        sen = r.choice(list(TITLES))
        s, need = signals_for(r, "any", co["industry"])
        s["stated_seniority"] = sen
        case.update(email=freemail(f, l, r), company_domain=co["domain"], signals=s)
        clue = {"logistics": "a haulage and freight company", "manufacturing": "a manufacturer",
                "healthcare_non_clinical": "a healthcare provider", "professional_services": "a consulting firm"}[co["industry"]]
        brief = (f"Sender: {f} {l}, {r.choice(TITLES[sen])} at '{co['first']}' (write only this one word as the company "
                 f"name). Say the company is {clue} in the {co['region']}. Personal email address. Need: {need}.")
        must, must_not = [co["first"]], [co["core"]]
    elif kind == "merged_record":
        lk, cos = _links(), _companies().set_index("account_id")
        dups = lk[lk["link_type"] == "merged_into"]
        options = [(d, v) for d, v in zip(dups["account_id"], dups["value"])
                   if cos.loc[d, "domain"] not in pick.used_domains and cos.loc[v, "domain"] not in pick.used_domains]
        d, v = options[r.randrange(len(options))]
        pick.take(cos.loc[d, "domain"])
        pick.take(cos.loc[v, "domain"])
        f, l = person(r)
        sen = r.choice(list(TITLES))
        s, need = signals_for(r, "any", cos.loc[v, "industry"])
        s["stated_seniority"] = sen
        case.update(email=f"{f}.{l}@{cos.loc[d, 'domain']}".lower(), account_id=v, signals=s)
        brief = f"Sender: {f} {l}, {r.choice(TITLES[sen])}, writing from their work address. Need: {need}."
        if _project_nouns(v):
            case["email_must_mention"] = [_project_nouns(v)]
            must_not = _project_nouns(v)
            brief += " They mention that Larkfield did a project for them before, without naming it."
    elif kind == "related_records":
        lk, cos = _links(), _companies().set_index("account_id")
        if i % 5 < 3:  # parent company with past work
            par = lk[lk["link_type"] == "parent"]
            options = []
            for a_id, parent in zip(par["account_id"], par["value"]):
                cs = pick.crm[(pick.crm["account_id"] == a_id) & ~pick.crm["domain"].isin(pick.used_domains)
                              & (pick.crm["do_not_contact"].astype(str).str.lower() != "true")]
                if _project_nouns(parent) and len(cs):
                    options.append((parent, cs.iloc[0].to_dict()))
            parent, c = options[r.randrange(len(options))]
            pick.take(c["domain"])
            s, need = signals_for(r, "any", c["industry"])
            parent_name = _core(cos.loc[parent, "company_name"])
            case.update(email=c["email"], signals=s, category="parent_company_client",
                        email_must_mention=[_project_nouns(parent) + [parent_name]])
            brief = (f"Sender: {c['first_name']}. They say their parent company has worked with Larkfield before and "
                     f"recommended them, without naming the parent or the project. Need: {need}.")
            must_not = _project_nouns(parent) + [parent_name]
        else:  # an earlier conversation recorded in the rep notes
            nt = _notes()[_notes()["text"].str.contains("paused|Budget not approved")]
            options = []
            for _, n in nt.iterrows():
                cs = pick.crm[(pick.crm["account_id"] == n["account_id"]) & ~pick.crm["domain"].isin(pick.used_domains)
                              & (pick.crm["do_not_contact"].astype(str).str.lower() != "true")]
                if len(cs) and n["account_id"] not in pick.linked:
                    options.append((n, cs.iloc[0].to_dict()))
            n, c = options[r.randrange(len(options))]
            pick.take(c["domain"])
            noun = re.search(r"(?:interested in|Project on) ([a-z -]+?)(?: work|\s+paused)", n["text"]).group(1)
            budget = "Budget" in n["text"]
            case.update(email=c["email"], category="earlier_conversation", accepted_tiers=["warm", "hot"],
                        signals={"pain": True, "budget": budget, "asks_for_call": True,
                                 "service_id": "svc_web_apps", "service_fit": "partial"},
                        email_must_mention=[[noun]])
            brief = (f"Sender: {c['first_name']}. They refer back to the project discussed with Larkfield last year and want to "
                     f"restart it{' now that the budget is approved' if budget else ''}, without naming the project or what it "
                     f"was about. Ask for a call.")
            return case | {"_brief": brief, "_targets": None, "_must": [], "_must_not": [noun]}
    elif kind == "distractor_name":
        known = pick.unique_company()
        new = NEW_COMPANIES[i % len(NEW_COMPANIES)]
        f, l = person(r)
        sen = r.choice(list(TITLES))
        s, need = signals_for(r, "any", "professional_services")
        s["stated_seniority"] = sen
        case.update(email=freemail(f, l, r), no_account=True, signals=s)
        rel = r.choice(["one of our customers", "my former employer", "a partner of ours"])
        brief = (f"Sender: {f} {l}, {r.choice(TITLES[sen])} at {new}, a new company. They mention {known['core']} as {rel}, "
                 f"which is NOT their own company. Personal email address. Need: {need}.")
        must = [new, known["core"]]
    targets = {k: bool(case["signals"].get(k, False)) for k in ("pain", "timeline", "budget", "asks_for_call")}
    return case | {"_brief": brief, "_targets": targets, "_must": must, "_must_not": must_not}


def _ask(client: SubAPIClient, system: str, text: str) -> str:
    resp = client.messages.create(model=config.MODEL, system=system, messages=[{"role": "user", "content": text}])
    return " ".join(b.text for b in resp.content if b.type == "text").strip()


def write(client: SubAPIClient, spec: dict) -> str:
    text = spec["_brief"]
    if spec["_targets"] is not None:
        text += "\n" + "\n".join(f"- {k}: {'REQUIRED' if v else 'FORBIDDEN'}" for k, v in spec["_targets"].items())
    if spec["_must"]:
        text += "\nThe message must contain exactly: " + "; ".join(spec["_must"])
    if spec["_must_not"]:
        text += "\nThe message must NOT contain: " + "; ".join(spec["_must_not"])
    return _ask(client, WRITER, text)


def check(spec: dict, message: str, client: SubAPIClient) -> tuple[bool, str]:
    low = message.lower()
    for s in spec["_must"]:
        if s.lower() not in low:
            return False, f"missing required text {s!r}"
    for s in spec["_must_not"]:
        if s.lower() in low:
            return False, f"contains forbidden text {s!r}"
    if spec["_targets"] is None:
        return True, "ok (no signal check for this type)"
    m = re.search(r"\{.*\}", _ask(client, READER, message), re.S)
    try:
        got = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        got = None
    if got is None:
        return False, "reader gave no JSON"
    diff = [k for k, v in spec["_targets"].items() if bool(got.get(k)) != v]
    return (not diff), ("ok" if not diff else f"reader disagrees on {diff}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=60)
    a = p.parse_args(argv)
    r = random.Random(SEED)
    base = json.loads((EVALS / "golden_v2_source.json").read_text())
    v1 = json.loads((EVALS / "golden_source.json").read_text())
    emails = {c["email"].lower() for c in base + v1} | {c["scoring_email"].lower() for c in base if c.get("scoring_email")}
    domains = {e.split("@")[-1] for e in emails} | {c["company_domain"] for c in base + v1 if c.get("company_domain")}
    cos = _companies().set_index("account_id")
    domains |= {cos.loc[c["account_id"], "domain"] for c in base if c.get("account_id")}
    pick = Picker(domains, r)
    client = SubAPIClient()
    scale = a.n / sum(n for _, n in MIX)
    kinds = [k for k, n in MIX for _ in range(max(1, round(n * scale)))]
    specs = [spec_for(kind, i, pick, r) for i, kind in enumerate(kinds, start=1)]  # records picked in a fixed order

    def generate(spec: dict) -> tuple[dict | None, list[str]]:
        lines = []
        for attempt in (1, 2):
            msg = write(client, spec)
            good, why = check(spec, msg, client)
            lines.append(f"{spec['id']} {spec['type']:22} try {attempt}: {why}")
            if good:
                return {k: v for k, v in spec.items() if not k.startswith("_")} | {"message": msg}, lines
        return None, lines

    from concurrent.futures import ThreadPoolExecutor
    out, log = [], []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for case, lines in pool.map(generate, specs):
            log += lines
            print(lines[-1], flush=True)
            if case is not None:
                out.append(case)
    (EVALS / "golden_v3_source.json").write_text(json.dumps(base + out, indent=1, ensure_ascii=False) + "\n")
    (EVALS / "golden_v3_generation.log").write_text("\n".join(log) + "\n")
    print(f"kept {len(out)} of {len(kinds)} generated leads; wrote {len(base) + len(out)} cases to evals/golden_v3_source.json")


if __name__ == "__main__":
    main()
