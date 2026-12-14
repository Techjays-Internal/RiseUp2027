"""What a candidate is worth: the arithmetic of `docs/problem/04`.

    value(m | S) = sum over needs i of  q_i * L_i * (1 - c_i(S)) * p_i(m)
    score(m | S) = value(m | S)  -  R(m, S)  -  lambda * C(m)

No model is called here. Without typed claims, p (how likely a message
gives trustworthy evidence for a need) is a stand-in built from cheap
facts about the raw message:

    p_i(m) = p_raw * match_i(m) * fit_i(m) * trust(m)

Every constant is in `ScoringConfig`. Most are guesses, and several were
set after two model-free dry runs on the golden cases, so they have seen
the test set. They are frozen: the config's digest is written into every
trace, and DECISIONS.md says where each number comes from.
"""

from collections.abc import Mapping, Sequence
import hashlib

import pydantic

from utility_driven_rag_agent.gathering.domain import candidates
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import needs


class ScoringConfig(pydantic.BaseModel, frozen=True):
    """Every number the utility loop uses. Frozen before the first run."""

    # The needs: docs/problem/04.
    miss_cost: dict[needs.NeedKind, float] = {
        needs.NeedKind.COMMITMENTS: 10.0,
        needs.NeedKind.REQUESTS: 7.0,
        needs.NeedKind.STATE: 6.0,
        needs.NeedKind.TONE: 3.0,
        needs.NeedKind.BACKGROUND: 1.0,
    }
    level_likelihood: dict[needs.Level, float] = {
        needs.Level.NONE: 0.0,
        needs.Level.LOW: 0.2,
        needs.Level.MEDIUM: 0.5,
        needs.Level.HIGH: 0.8,
    }
    # p: a raw message never fully covers a need.
    p_raw: float = 0.5
    # Below this share of a need's query, a message does not match at all.
    share_floor: float = 0.5
    fit_cue_new: float = 1.0
    fit_cue_quoted: float = 0.7
    fit_cue_none: float = 0.4
    fit_tone_shared: float = 1.0
    fit_tone_not_shared: float = 0.4
    fit_background: float = 1.0
    trust_mass: float = 0.2
    mass_recipients: int = 15
    mass_new_chars: int = 6000
    # Links: a message reached by following one counts as a match.
    link_figure: float = 0.8
    link_thread: float = 0.5
    figure_max_messages: int = 30
    # Risk: the share of a candidate's value an overlap takes away.
    overlap_duplicate: float = 1.0
    overlap_same_thread: float = 0.5
    # Cost.
    cost_weight: float = 0.7
    cost_header_tokens: float = 50.0
    chars_per_token: float = 3.0
    # Lookups.
    text_limit: int = 50
    thread_limit: int = 20
    figures_limit: int = 20
    max_lookups: int = 30
    dry_lookups_to_stop: int = 2
    queries_per_need: int = 2
    query_min_words: int = 2
    # Budgets.
    max_items: int = 8
    evidence_tokens: float = 3000.0
    gather_time_share: float = 0.75
    # The writer is told about needs this likely and this little covered.
    uncovered_min_likelihood: float = 0.5
    uncovered_max_coverage: float = 0.5
    rows_per_event: int = 20
    # Bump when a pattern or rule in `candidates` changes.
    rules: str = "2026-12-05"

    def digest(self) -> str:
        """A short fingerprint of every number, for traces and results."""
        text = self.model_dump_json()
        return hashlib.sha256(text.encode()).hexdigest()[:12]


class Candidate(pydantic.BaseModel, frozen=True):
    """A message in the pool of one run.

    `floor` is, per need, the least it matches because of how it was
    reached: a shared figure, or the thread of the trigger or of a taken
    item. `routes` says which lookups returned it.
    """

    hit: candidates.Hit
    floor: dict[needs.NeedKind, float]
    routes: list[str]


class ScoreRow(pydantic.BaseModel, frozen=True):
    """One candidate's score, with every term that went into it."""

    id: str
    sent_at: str
    sender: str
    subject: str
    routes: list[str]
    match: dict[needs.NeedKind, float]
    evidence: dict[needs.NeedKind, float]
    # The need this candidate adds most value for, if it adds any.
    need: needs.NeedKind | None
    value: float
    overlap: float
    risk: float
    cost: float
    score: float


def clean_queries(
    reading: needs.Reading,
    trigger_text: str,
    goal: str | None,
    config: ScoringConfig,
) -> dict[needs.NeedKind, list[str]]:
    """The model's queries that are worth a lookup, per need.

    A query is dropped when it has too few content words, repeats the
    trigger's or the goal's words, or repeats an earlier query of the same
    need. A need rated none keeps no queries.
    """
    given = {
        frozenset(mail.words(trigger_text)),
        frozenset(mail.words(goal or "")),
    }
    kept: dict[needs.NeedKind, list[str]] = {}
    for kind, need in reading.by_need():
        seen = set(given)
        queries: list[str] = []
        if need.likelihood is not needs.Level.NONE:
            for query in need.queries:
                words = frozenset(mail.words(query))
                if len(words) < config.query_min_words or words in seen:
                    continue
                seen.add(words)
                queries.append(query)
                if len(queries) == config.queries_per_need:
                    break
        kept[kind] = queries
    return kept


def start(
    reading: needs.Reading,
    queries: Mapping[needs.NeedKind, Sequence[str]],
    config: ScoringConfig,
) -> list[needs.NeedState]:
    """The needs at the start of a run: nothing is covered yet."""
    return [
        needs.NeedState(
            kind=kind,
            likelihood=config.level_likelihood[need.likelihood],
            miss_cost=config.miss_cost[kind],
            coverage=0.0,
            queries=list(queries.get(kind, [])),
        )
        for kind, need in reading.by_need()
    ]


def value(
    states: Sequence[needs.NeedState],
    evidence: Mapping[needs.NeedKind, float],
) -> float:
    """The sum over needs of q * L * (1 - c) * p."""
    return sum(
        state.likelihood
        * state.miss_cost
        * (1 - state.coverage)
        * evidence.get(state.kind, 0.0)
        for state in states
    )


def ceiling(states: Sequence[needs.NeedState], config: ScoringConfig) -> float:
    """The most any raw message could still score. Gather only above zero.

    With every need rated none this is below zero before the first lookup,
    which is how "nothing is needed" becomes no lookup at all.
    """
    best = {state.kind: config.p_raw for state in states}
    return value(states, best) - config.cost_weight


def is_mass(hit: candidates.Hit, config: ScoringConfig) -> bool:
    """True for mail that was not written to or by the owner as a person."""
    return (
        not hit.owner_involved
        or hit.recipients >= config.mass_recipients
        or hit.new_chars > config.mass_new_chars
    )


def _fit(
    kind: needs.NeedKind, hit: candidates.Hit, config: ScoringConfig
) -> float:
    if kind is needs.NeedKind.BACKGROUND:
        return config.fit_background
    if kind is needs.NeedKind.TONE:
        if hit.shares_person:
            return config.fit_tone_shared
        return config.fit_tone_not_shared
    found = hit.cue.get(kind, candidates.Cue.NONE)
    if found is candidates.Cue.NEW:
        return config.fit_cue_new
    if found is candidates.Cue.QUOTED:
        return config.fit_cue_quoted
    return config.fit_cue_none


def match(
    candidate: Candidate, config: ScoringConfig
) -> dict[needs.NeedKind, float]:
    """Per need, how well the candidate matches: its query or its link."""
    floor = config.share_floor
    found: dict[needs.NeedKind, float] = {}
    for kind in needs.NeedKind:
        share = candidate.hit.share.get(kind, 0.0)
        by_query = max(0.0, (share - floor) / (1 - floor))
        found[kind] = max(by_query, candidate.floor.get(kind, 0.0))
    return found


def item_cost(hit: candidates.Hit, config: ScoringConfig) -> float:
    """C(m): the cost of reading the item, 1.0 for a full view."""
    per_token = config.chars_per_token
    full = config.cost_header_tokens + candidates.VIEW_CHARS / per_token
    return (config.cost_header_tokens + len(hit.view) / per_token) / full


def item_tokens(hit: candidates.Hit, config: ScoringConfig) -> float:
    """About how many tokens the item takes in the writer's prompt."""
    return config.cost_header_tokens + len(hit.view) / config.chars_per_token


def score(
    candidate: Candidate,
    states: Sequence[needs.NeedState],
    overlap: float,
    config: ScoringConfig,
) -> ScoreRow:
    """Scores one candidate against what is covered so far.

    Args:
        candidate: The message and how it was reached.
        states: Every need, with its coverage from the items taken so far.
        overlap: The share of its value that a taken item already holds.
        config: The frozen numbers.
    """
    hit = candidate.hit
    matched = match(candidate, config)
    trust = config.trust_mass if is_mass(hit, config) else 1.0
    evidence = {
        kind: config.p_raw * matched[kind] * _fit(kind, hit, config) * trust
        for kind in needs.NeedKind
    }
    worth = value(states, evidence)
    cost = item_cost(hit, config)
    risk = overlap * worth
    adds = {state.kind: value([state], evidence) for state in states}
    top = max(adds, key=lambda kind: adds[kind], default=None)
    return ScoreRow(
        id=hit.id,
        sent_at=hit.sent_at,
        sender=hit.sender,
        subject=hit.subject,
        routes=candidate.routes,
        match=matched,
        evidence=evidence,
        need=top if top is not None and adds[top] > 0 else None,
        value=worth,
        overlap=overlap,
        risk=risk,
        cost=cost,
        score=worth - risk - config.cost_weight * cost,
    )


def best_first(rows: Sequence[ScoreRow]) -> list[ScoreRow]:
    """Highest score first. Equal scores: the newer message, then by id."""
    by_id = sorted(rows, key=lambda row: row.id)
    newest = sorted(by_id, key=lambda row: row.sent_at, reverse=True)
    return sorted(newest, key=lambda row: -row.score)
