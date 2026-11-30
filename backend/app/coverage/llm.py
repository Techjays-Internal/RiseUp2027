"""The ranking LLM call — one bounded `json_object` request per attempt.

Real OpenAI API (key from env, see backend/.env — never committed). The
graph (graph.py) is responsible for retrying/falling back; this module just
makes one call and validates its shape.

Traced via Langfuse (self-hosted, see ../../../langfuse at the Riseup lab
root) — `langfuse.openai.OpenAI` is a drop-in replacement for the real
`openai.OpenAI` client that transparently logs every call (prompt,
completion, latency, retry) to Langfuse when LANGFUSE_PUBLIC_KEY/
LANGFUSE_SECRET_KEY are set, and is a silent no-op otherwise — tracing is
opt-in, never required for the agent to function.
"""

import base64
import json

# Langfuse's drop-in OpenAI client traces every call when its keys are set, and
# is a silent no-op otherwise. It's optional: on slim deploys (e.g. Vercel,
# where we keep the function small) langfuse may not be installed, so fall back
# to the plain OpenAI client. Tracing is a nice-to-have, never required.
try:
    from langfuse.openai import OpenAI
except ImportError:  # pragma: no cover - exercised only on slim installs
    from openai import OpenAI

from ..config import settings
from .models import AbsenceEvent, Candidate, Territory

# Vertex AI auth state, lazily initialised on first LLM call. We keep the
# service-account Credentials object around and let google-auth refresh the
# short-lived OAuth token when it expires, rather than re-parsing the key JSON
# on every request.
_vertex_creds = None
_vertex_project: str | None = None

SYSTEM_PROMPT = """You are the Territory Coverage Agent for an FMCG/pharma \
field-force platform. A Sales Officer is absent and a territory needs a \
replacement. You are given the territory, the absence event, and a \
pre-filtered shortlist of certified candidates with deterministic scores \
(product match, proximity, workload, performance) plus their most recent \
training and assessment history.

Rank every candidate from best (1) to worst, and give a confidence (0-1) and \
a short rationale for each — ground the rationale in the specific scores and \
history you were given, don't invent facts not present in the input.

Respond with ONLY a JSON object of this exact shape, one entry per candidate, \
ranks 1..N with no gaps or repeats:
{"ranking": [{"so_id": "SO-001", "rank": 1, "confidence": 0.82, "rationale": "..."}]}
"""


def _vertex_credentials():
    """Decode the base64 service-account JSON once, then hand back a live
    (auto-refreshing) Credentials object. Raises if the key isn't configured —
    the graph wraps LLM calls in try/except, so a missing key just drops the
    agent to its deterministic fallback rather than crashing a request."""
    global _vertex_creds, _vertex_project
    if not settings.google_service_account_b64:
        raise RuntimeError("GOOGLE_SERVICE_ACCOUNT_B64 is not set")

    # Imported lazily so the module still loads on installs without google-auth
    # (e.g. a test run that only exercises the deterministic fallback path).
    import google.auth.transport.requests
    from google.oauth2 import service_account

    if _vertex_creds is None:
        info = json.loads(base64.b64decode(settings.google_service_account_b64))
        _vertex_project = info["project_id"]
        _vertex_creds = service_account.Credentials.from_service_account_info(
            info, scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
    if not _vertex_creds.valid:
        _vertex_creds.refresh(google.auth.transport.requests.Request())
    return _vertex_creds


def get_client() -> OpenAI:
    # Google Gemini on Vertex AI via its OpenAI-compatible endpoint. We mint a
    # short-lived OAuth token from the elevetr Vertex service account and point
    # base_url at Vertex's /endpoints/openapi route, so this plain OpenAI client
    # transparently talks to gemini-3.5-flash-lite with no call-site changes.
    # Shared across coverage.llm (ranking), coverage.development (swap-vs-train),
    # roster, and training so all four agents hit the same Gemini config — and
    # all get Langfuse tracing from the same wrapped client when enabled.
    creds = _vertex_credentials()
    loc = settings.google_cloud_location
    host = "aiplatform.googleapis.com" if loc == "global" else f"{loc}-aiplatform.googleapis.com"
    base_url = f"https://{host}/v1/projects/{_vertex_project}/locations/{loc}/endpoints/openapi"
    return OpenAI(api_key=creds.token, base_url=base_url)


_client = get_client  # internal alias, kept for existing call sites below


def build_user_prompt(
    event: AbsenceEvent, territory: Territory, candidates: list[Candidate]
) -> str:
    payload = {
        "absence_event": {
            "event_id": event.event_id,
            "territory_id": event.territory_id,
            "reason": event.reason,
            "start_date": event.start_date,
        },
        "territory": {
            "territory_id": territory.territory_id,
            "name": territory.name,
            "region_code": territory.region_code,
            "demand_tier": territory.demand_tier,
            "primary_products": territory.primary_products,
        },
        "candidates": [c.to_llm_dict() for c in candidates],
    }
    return json.dumps(payload, indent=2)


def validate_ranking(raw: dict, candidate_ids: set[str]) -> list[dict]:
    """Raise ValueError with a message suitable for feeding back to the model
    on any shape mismatch. Returns the ranking list sorted by rank if valid."""
    if "ranking" not in raw or not isinstance(raw["ranking"], list):
        raise ValueError('missing or non-list "ranking" key')

    ranking = raw["ranking"]
    if len(ranking) != len(candidate_ids):
        raise ValueError(
            f"expected exactly {len(candidate_ids)} ranking entries, got {len(ranking)}"
        )

    seen_ids = set()
    seen_ranks = set()
    for entry in ranking:
        for key in ("so_id", "rank", "confidence", "rationale"):
            if key not in entry:
                raise ValueError(f'ranking entry missing required key "{key}"')
        if entry["so_id"] not in candidate_ids:
            raise ValueError(f'unknown so_id "{entry["so_id"]}" not in shortlist')
        if not isinstance(entry["confidence"], (int, float)) or not (
            0 <= entry["confidence"] <= 1
        ):
            raise ValueError(f'confidence for {entry["so_id"]} must be a number in [0, 1]')
        seen_ids.add(entry["so_id"])
        seen_ranks.add(entry["rank"])

    if seen_ids != candidate_ids:
        raise ValueError("ranking does not cover every shortlisted candidate exactly once")
    if seen_ranks != set(range(1, len(candidate_ids) + 1)):
        raise ValueError(f"rank values must be exactly 1..{len(candidate_ids)} with no gaps/repeats")

    return sorted(ranking, key=lambda e: e["rank"])


def call_ranker(messages: list[dict]) -> str:
    """One LLM call. Raises on any transport/API error — caller (graph.py)
    decides whether that counts as a retryable failure."""
    completion = _client().chat.completions.create(
        model=settings.gemini_model,
        response_format={"type": "json_object"},
        messages=messages,
    )
    return completion.choices[0].message.content or "{}"
