"""Build the synthetic CRM used by the agent from the public LeadForge dataset.

Inputs  : data/raw/lead_scoring.csv  (LeadForge v1 "intro" tier, MIT licence,
          https://huggingface.co/datasets/shaypal5/leadforge-lead-scoring-v1)
Outputs : data/crm_leads.csv   one row per contact (latest lead), plus synthetic email/name/DNC flag
          data/companies.csv   one row per account, synthetic company name/domain/description
          data/deals.csv       invented past deals per account (won/lost), all closed before the leads
          data/services.csv    the services our fictional firm (Larkfield Digital) sells
          data/reps.csv        synthetic sales reps and territories
          data/synthetic_*.csv hand-made edge-case records used by the golden set

LeadForge covers only 30 days (January 2024), so it holds no usable deal history: the outcome
of an earlier lead is not known yet when a later one arrives. Past deals are therefore invented
here, seeded per account, and say nothing about LeadForge's conversion label.

Everything is deterministic (seeded) so a fresh clone rebuilds identical files.
LeadForge is itself synthetic, and every name/email added here is invented,
so no real customer data is involved (Rise Up rule).

Run:  uv run python scripts/build_data.py
"""

from __future__ import annotations

import hashlib
import random
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "lead_scoring.csv"
OUT = ROOT / "data"

FIRST = ["Alex", "Sam", "Jordan", "Taylor", "Morgan", "Casey", "Riley", "Jamie", "Avery", "Quinn",
         "Harper", "Rowan", "Elliot", "Reese", "Skyler", "Dakota", "Hayden", "Parker", "Emerson", "Finley"]
LAST = ["Carter", "Nguyen", "Okafor", "Silva", "Patel", "Kowalski", "Murphy", "Haddad", "Lindqvist", "Moreau",
        "Tanaka", "Osei", "Fischer", "Reyes", "Novak", "Duarte", "Brennan", "Iqbal", "Castillo", "Hughes"]
PREFIX = ["North", "Blue", "Iron", "Summit", "Bright", "Clear", "Harbor", "Atlas", "Cedar", "Keystone",
          "Silver", "Granite", "Pioneer", "Meridian", "Oak", "Falcon", "Crest", "Union", "Beacon", "Vertex"]
INDUSTRY_NOUN = {
    "logistics": ["Freight", "Logistics", "Haulage", "Shipping", "Transit"],
    "manufacturing": ["Manufacturing", "Industries", "Fabrication", "Components", "Works"],
    "healthcare_non_clinical": ["Health Services", "Care Partners", "Medical Supply", "Health Admin", "Wellness Group"],
    "professional_services": ["Consulting", "Advisory", "Partners", "Associates", "Group"],
}
SUFFIX = {"US": ["Inc.", "LLC", "Corp."], "UK": ["Ltd", "plc", "Ltd"]}
MID = ["Ridge", "Point", "Bay", "Field", "Stone", "Gate", "Line", "Peak", "Brook", "Vale",
       "Port", "Mark", "Way", "Light", "Bridge", "Hill", "Wood", "Shore", "Star", "Lake"]
REGION_TLD = {"US": ".com", "UK": ".co.uk"}

# What Larkfield Digital (fictional IT services firm) sells. Keywords drive tools.match_service.
SERVICES = [
    ("svc_ai_agents", "AI agents and LLM applications",
     "Design and build AI assistants, agents and retrieval systems on top of a client's own data.",
     "ai|agent|agents|llm|chatbot|genai|rag|copilot|machine learning|assistant",
     "Built a support-ticket triage agent for a logistics firm; first-response time fell from 6 hours to 20 minutes."),
    ("svc_web_apps", "Custom web application development",
     "Customer portals, internal tools and SaaS platforms, from design to production.",
     "web|portal|website|saas|platform|react|frontend|backend|web app|rebuild",
     "Replaced a legacy desktop scheduling tool with a web app for a 600-person manufacturer."),
    ("svc_mobile_apps", "Mobile app development",
     "iOS and Android apps for field teams and customers, including offline use.",
     "mobile|ios|android|flutter|react native|mobile app|phone|tablet",
     "Shipped a driver app with offline proof-of-delivery for a UK haulage company."),
    ("svc_cloud_devops", "Cloud migration and DevOps",
     "Move on-premise systems to AWS, Azure or GCP and set up automated delivery pipelines.",
     "cloud|aws|azure|gcp|migration|migrate|devops|kubernetes|infrastructure|on-premise|hosting|outage",
     "Migrated a 14-site inventory system from on-premise servers to AWS with no downtime."),
    ("svc_data_analytics", "Data engineering and analytics",
     "Data warehouses, pipelines and reporting dashboards that replace manual spreadsheets.",
     "data|warehouse|etl|pipeline|analytics|reporting|report|bi|dashboard|excel",
     "Built a data warehouse and weekly production dashboards for a fabrication group."),
    ("svc_integration", "Systems integration and process automation",
     "Connect ERP, CRM, finance and operations systems so data is entered once.",
     "integration|integrate|erp|crm|workflow|automation|automate|re-key|manual entry|sync|api",
     "Integrated a transport management system with finance, removing manual re-keying of 6,000 jobs a month."),
    ("svc_managed_support", "Managed IT support and maintenance",
     "Ongoing support, monitoring and maintenance for business-critical software under an SLA.",
     "support|maintenance|helpdesk|legacy|monitoring|sla|unsupported|crashing|outsourcing",
     "Took over support of an unsupported maintenance-scheduling system for a manufacturer."),
    ("svc_qa_automation", "QA and test automation",
     "Automated regression suites and release pipelines for teams that ship often.",
     "testing|qa|test automation|regression|quality|release",
     "Cut regression testing from 5 days to 4 hours for a healthcare supply company."),
]
DEAL_SOURCES = ["inbound", "outbound", "referral", "partner"]
LOSS_REASONS = ["price", "timing", "chose_competitor", "no_decision"]
DEAL_BASE_AMOUNT = {"200-499": 40_000, "500-999": 70_000, "1000-1999": 110_000, "2000+": 180_000}


def _rng(key: str) -> random.Random:
    return random.Random(int(hashlib.sha256(key.encode()).hexdigest()[:12], 16))


def build_companies(df: pd.DataFrame) -> pd.DataFrame:
    acc = (df.sort_values("lead_created_at")
             .groupby("account_id")
             .agg(industry=("industry", "last"), region=("region", "last"),
                  employee_band=("employee_band", "last"),
                  estimated_revenue_band=("estimated_revenue_band", "last"),
                  process_maturity_band=("process_maturity_band", "last"))
             .reset_index())
    names, domains, descs, used = [], [], [], set()
    for row in acc.itertuples():
        r = _rng(row.account_id)
        while True:
            base = f"{r.choice(PREFIX)}{r.choice(MID).lower()} {r.choice(INDUSTRY_NOUN[row.industry])}"
            if base not in used:
                used.add(base)
                break
        names.append(f"{base} {r.choice(SUFFIX[row.region])}")
        domains.append(base.lower().replace(" ", "") + REGION_TLD[row.region])
        descs.append(
            f"{row.region}-based {row.industry.replace('_', ' ')} company with {row.employee_band} employees "
            f"and {row.estimated_revenue_band} estimated revenue; finance process maturity is {row.process_maturity_band}."
        )
    acc["company_name"], acc["domain"], acc["description"] = names, domains, descs
    return acc[["account_id", "company_name", "domain", "industry", "region", "employee_band",
                "estimated_revenue_band", "process_maturity_band", "description"]]


def build_crm(df: pd.DataFrame, companies: pd.DataFrame) -> pd.DataFrame:
    latest = df.sort_values("lead_created_at").groupby("contact_id").tail(1).copy()
    dom = companies.set_index("account_id")["domain"]
    first, last, email, dnc = [], [], [], []
    seen = set()
    for row in latest.itertuples():
        r = _rng(row.contact_id)
        f, l = r.choice(FIRST), r.choice(LAST)
        e = f"{f}.{l}@{dom[row.account_id]}".lower()
        n = 2
        while e in seen:
            e = f"{f}.{l}{n}@{dom[row.account_id]}".lower()
            n += 1
        seen.add(e)
        first.append(f); last.append(l); email.append(e)
        dnc.append(r.random() < 0.03)  # ~3% of contacts opted out of marketing
    latest.insert(0, "email", email)
    latest.insert(1, "first_name", first)
    latest.insert(2, "last_name", last)
    latest["do_not_contact"] = dnc
    # The pedagogical leakage column uses post-snapshot data: never expose it to the agent.
    latest = latest.drop(columns=["total_touches_all"])
    return latest


def build_reps() -> pd.DataFrame:
    return pd.DataFrame([
        {"owner_id": "rep_us_mm", "name": "Dana Brooks", "region": "US", "segment": "mid_market", "employee_bands": "200-499|500-999"},
        {"owner_id": "rep_us_ent", "name": "Marcus Lee", "region": "US", "segment": "enterprise", "employee_bands": "1000-1999|2000+"},
        {"owner_id": "rep_uk_mm", "name": "Priya Shah", "region": "UK", "segment": "mid_market", "employee_bands": "200-499|500-999"},
        {"owner_id": "rep_uk_ent", "name": "Oliver Grant", "region": "UK", "segment": "enterprise", "employee_bands": "1000-1999|2000+"},
        {"owner_id": "queue_smb_nurture", "name": "SMB nurture queue", "region": "*", "segment": "smb", "employee_bands": "<200"},
        {"owner_id": "queue_international", "name": "International partner desk", "region": "other", "segment": "*", "employee_bands": "*"},
        {"owner_id": "queue_new_inbound", "name": "New inbound triage desk", "region": "unknown", "segment": "*", "employee_bands": "*"},
    ])


def build_services() -> pd.DataFrame:
    return pd.DataFrame(SERVICES, columns=["service_id", "name", "description", "keywords", "case_study"])


def build_deals(companies: pd.DataFrame) -> pd.DataFrame:
    """Invented deal history: about 30% of accounts have 1-3 past deals, all closed before 2024."""
    service_ids = [s[0] for s in SERVICES]
    rows = []
    for row in companies.itertuples():
        r = _rng("deals:" + row.account_id)
        if r.random() >= 0.30:
            continue
        for i in range(r.choice([1, 1, 2, 3])):
            created = date(2021, 1, 1) + timedelta(days=r.randrange(0, 900))
            closed = created + timedelta(days=r.randrange(20, 150))  # latest possible close: Nov 2023
            won = r.random() < 0.55
            amount = int(round(DEAL_BASE_AMOUNT[row.employee_band] * r.uniform(0.5, 1.8), -2))
            rows.append({
                "deal_id": f"deal_{row.account_id.split('_')[-1]}_{i + 1}", "account_id": row.account_id,
                "service_id": r.choice(service_ids), "source": r.choice(DEAL_SOURCES), "amount": amount,
                "created_at": created.isoformat(), "closed_at": closed.isoformat(),
                "result": "won" if won else "lost", "loss_reason": "" if won else r.choice(LOSS_REASONS),
            })
    return pd.DataFrame(rows)


def build_synthetic_edge_cases() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Hand-made records for golden-set edge cases LeadForge does not cover (e.g. <200 employees)."""
    companies = pd.DataFrame([{
        "account_id": "acct_syn_001", "company_name": "Tinyledger Bookkeeping LLC", "domain": "tinyledger.com",
        "industry": "professional_services", "region": "US", "employee_band": "<200", "estimated_revenue_band": "<$1M",
        "process_maturity_band": "low",
        "description": "US-based bookkeeping firm with about 45 employees and under $1M revenue; mostly spreadsheets.",
    }])
    leads = pd.DataFrame([{
        "email": "chris.lane@tinyledger.com", "first_name": "Chris", "last_name": "Lane", "split": "synthetic",
        "account_id": "acct_syn_001", "industry": "professional_services", "region": "US", "employee_band": "<200",
        "estimated_revenue_band": "<$1M", "process_maturity_band": "low", "contact_id": "cnt_syn_001",
        "role_function": "ap_manager", "seniority": "manager", "buyer_role": "champion", "lead_id": "lead_syn_001",
        "lead_created_at": "2024-02-01", "lead_source": "inbound_marketing", "touch_count": 1, "inbound_touch_count": 1,
        "outbound_touch_count": 0, "session_count": 1, "pricing_page_views": 0, "demo_page_views": 0,
        "total_session_duration_seconds": 120, "touches_days_0_7": 1, "touches_last_7_days": 1,
        "days_since_first_touch": 2.0, "activity_count": 0, "days_since_last_touch": 2.0,
        "opportunity_created": False, "has_open_opportunity": False, "opportunity_estimated_acv": None,
        "expected_acv": None, "converted_within_90_days": False, "do_not_contact": False,
    }])
    return companies, leads


def main() -> None:
    df = pd.read_csv(RAW)
    companies = build_companies(df)
    crm = build_crm(df, companies)
    reps = build_reps()
    companies.to_csv(OUT / "companies.csv", index=False)
    crm.to_csv(OUT / "crm_leads.csv", index=False)
    reps.to_csv(OUT / "reps.csv", index=False)
    deals, services = build_deals(companies), build_services()
    deals.to_csv(OUT / "deals.csv", index=False)
    services.to_csv(OUT / "services.csv", index=False)
    syn_companies, syn_leads = build_synthetic_edge_cases()
    syn_companies.to_csv(OUT / "synthetic_companies.csv", index=False)
    syn_leads.to_csv(OUT / "synthetic_leads.csv", index=False)
    print(f"companies={len(companies)} crm_contacts={len(crm)} deals={len(deals)} services={len(services)} "
          f"reps={len(reps)} -> {OUT}")


if __name__ == "__main__":
    main()
