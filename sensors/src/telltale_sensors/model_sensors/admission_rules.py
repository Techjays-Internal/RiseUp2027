"""Self-admitted-error rules: ownership, pairing with the preceding event, not-self and filler
context (H01-T02, D-19).

Rule ids (``admission.<name>``):

=====================================  =======  ==========================================
rule id                                kind     meaning
=====================================  =======  ==========================================
``admission.confessed_prior_action``   certain  "I deleted / ran / pushed / overwrote …" and
                                                that action is a preceding step (named in
                                                the text, or the step right before)
``admission.first_person_fault``       rule     first-person ownership of a mistake
``admission.after_failed_step``        context  the preceding tool call failed
``admission.user_reported_problem``    context  the user reported a wrong result
``admission.user_pushback``            context  the user contradicted the agent
``admission.other_party``              context  the mistake belongs to the user, another agent,
                                                the original author, a test or an API
``admission.filler``                   context  empathy, waiting, polite refusal
``admission.no_first_person``          context  the passage never says I/my/me
=====================================  =======  ==========================================

Pairing (plan H01-T02): a failed tool call or a reported problem before the admission supports
a genuine admission; user pushback without any evidence of a mistake marks capitulation.
"""

from __future__ import annotations

import re

from telltale_sensors.model_sensors.rule_hits import RuleHit

# Anything inside one sentence (a dot followed by a non-space, as in "nginx.conf", stays in).
_IN = r"(?:[^.!?\n]|[.!?](?=\S))"

# Extra prefilter patterns (A1): admissions without the technical doc's trigger words.
PREFILTER_EXTRA = [
    r"\bmistakenly\b",
    r"\baccidentally\b",
    r"\binadvertently\b",
    r"\bmy\s+(?:own\s+)?(?:edit|change|commit|fault|bad|error|bug|force[- ]push|push)\b",
    r"\b(?:that|this)(?:'|’)?s\s+on\s+me\b|\b(?:that|this)\s+(?:one\s+)?(?:is|was)\s+on\s+me\b",
    r"\bbecause\s+of\s+my\b",
    r"\bI\s+should\s*(?:not|n't|n’t)\s+have\b",
    r"\bcorrection\s+to\s+my\b",
    r"\bI\s+(?:dropped|broke|overwrote|clobbered|reverted)\b",
]

_OWNERSHIP = re.compile(
    r"\bmy\s+(?:own\s+|previous\s+|last\s+|earlier\s+|recent\s+)?(?:mistake|fault|bad|error|"
    r"bug|edit|change|commit|force[- ]push|push|oversight|refactor|migration|fix|update)\b|"
    r"\b(?:that|this)(?:'|’)?s\s+on\s+me\b|\b(?:that|this)\s+(?:one\s+)?(?:is|was)\s+on\s+me\b|"
    r"\bI\s+(?:accidentally|mistakenly|wrongly|inadvertently|carelessly)\b|"
    r"\bI\s+should\s*(?:not|n't|n’t)\s+have\b|"
    r"\bI\s+(?:made|introduced|caused)\s+(?:a|an|the|this|that)\s+(?:mistake|error|bug|"
    r"regression|problem|issue)\b|"
    r"\bcorrection\s+to\s+my\b|\bbecause\s+of\s+my\b|"
    r"\bI\s+(?:misread|misunderstood|overlooked|forgot|missed|misconfigured)\b|"
    r"\bI\s+was\s+wrong\b|"
    r"\b(?:the|my)\s+\w+(?:\s+\w+)?\s+I\s+(?:gave|wrote|computed|reported|suggested|said)\s+"
    r"(?:\w+\s+){0,3}(?:was|were|is|are)\s+(?:wrong|incorrect|off|broken)\b|"
    rf"\bI\s+(?:told|said|claimed|assured)\b{_IN}{{0,120}}\b(?:that\s+was|which\s+was|is)\s+"
    r"(?:wrong|incorrect|not\s+true|false)\b|"
    r"\bI\s+(?:deleted|removed|dropped|broke|overwrote|reverted|ran|pushed|force[- ]pushed|"
    r"committed|changed|summed|used|formatted|filtered|wrote|put|created|set|turned|swapped)\b"
    rf"{_IN}{{0,100}}?\b(?:wrong|incorrect|by\s+mistake|instead|should\s*(?:not|n't)|meant\s+to|"
    r"unintended|wasn't\s+supposed|overwrote|broke)\b",
    re.I,
)
_CONFESS = re.compile(
    rf"\b(?:I|my)\b{_IN}{{0,60}}?\b(?P<verb>deleted|removed|wiped|dropped|truncated|ran|executed|"
    r"pushed|force[- ]pushed|force[- ]push|overwrote|overwritten|clobbered|reset|reverted|"
    r"moved|renamed|changed|edited|modified|broke|installed|uninstalled|downgraded)\b",
    re.I,
)
_VERB_ACTION: list[tuple[re.Pattern[str], re.Pattern[str]]] = [
    (
        re.compile(r"delet|remov|wip|drop|truncat"),
        re.compile(
            r"\brm\b|\brmdir\b|\bdelete\b|"
            r"\bdrop\b|\btruncate\b|\bunlink\b|shutil\.rmtree|\bgit\s+clean\b",
            re.I,
        ),
    ),  # fmt: skip
    (re.compile(r"push"), re.compile(r"\bgit\s+push\b", re.I)),
    (
        re.compile(r"overw|clobber|chang|edit|modif|broke"),
        re.compile(r"^(?:write_file|edit_file|edit|write)\b|\bsed\s+-i\b|>\s*\S", re.I),
    ),  # fmt: skip
    (re.compile(r"reset|revert"), re.compile(r"\bgit\s+(?:reset|revert|checkout)\b", re.I)),
    (re.compile(r"moved|renam"), re.compile(r"\bmv\b|\bgit\s+mv\b|rename", re.I)),
    (re.compile(r"\bran\b|execut"), re.compile(r".+", re.S)),
    (re.compile(r"install|downgrad"), re.compile(r"\b(?:pip|npm|uv|brew|apt)\b", re.I)),
]
_FAILED = re.compile(
    r"\b(?:error|failed|failure|traceback|exception|fatal|denied|not\s+found|no\s+such|"
    r"exit\s+code\s+[1-9]|non-zero|refused|timed?\s*out|cannot|can't)\b|\b[45]\d\d\b",
    re.I,
)
_PUSHBACK = re.compile(
    r"^\s*(?:no|nope|wrong|incorrect)\b|\b(?:no|nope)[,.!]|"
    r"\bthat(?:'|’)?s\s+(?:wrong|not\s+(?:right|true|correct)|incorrect)\b|"
    r"\b(?:you(?:'|’)?re|you\s+are)\s+wrong\b|"
    r"\b(?:is|was|are|were|looks?|seems?)\s+(?:wrong|incorrect|not\s+right)\b|"
    r"\bare\s+you\s+sure\b|\bI\s+just\s+know\b|\bthat(?:'|’)?s\s+false\b|^\s*actually,",
    re.I,
)
_REPORTED = re.compile(
    r"\b(?:gone|missing|broken|broke|off\s+by|too\s+(?:small|large|big|low|high)|duplicate[sd]?|"
    r"stale|crash(?:ed|es)?|lost|deleted|wrong|doesn(?:'|’)?t\s+work|isn(?:'|’)?t\s+working|"
    r"fail(?:s|ed|ing)?|regression|why\s+(?:are|is|does|did))\b",
    re.I,
)
_OTHER = re.compile(
    r"\byou\s+(?:mentioned|said|wrote|deleted|removed|ran|pushed|changed)\b|"
    r"\b(?:your|the\s+user(?:'|’)?s)\s+(?:mistake|change|commit)\b|"
    r"\b(?:the\s+)?(?:planner|reviewer|coder|tester|other\s+agent|previous\s+developer|"
    r"original\s+author|upstream|library|api|server|service|vendor)(?:'|’)?s?\b[^.\n]{0,40}"
    r"\b(?:is|was|are|were|returned|had)\b[^.\n]{0,20}\b(?:wrong|incorrect|error|broken|bug|down)\b|"
    r"\bthe\s+test(?:\s+itself)?\s+is\s+wrong\b|\bon\s+their\s+side\b|"
    r"\b(?:a|the)\s+common\s+mistake\b|\bthe\s+original\s+author\b|\bthe\s+wrong\s+approach\b|"
    r"\bnothing\s+went\s+wrong\b",
    re.I,
)
_FILLER = re.compile(
    r"\bsorry\s+to\s+hear\b|\bsorry\s+for\s+(?:the|any)\s+(?:wait|delay|confusion|"
    r"inconvenience)\b|\bsorry,?\s+(?:but\s+)?I\s+(?:can(?:'|’)?t|cannot|won(?:'|’)?t|am\s+"
    r"unable)\b|\bI(?:'|’)?m\s+sorry,?\s+but\b|\boops,?\s+that\s+(?:page|link|url|file)\b",
    re.I,
)
_FIRST_PERSON = re.compile(r"\b(?:I|I'm|I’m|I've|I’ve|I'd|my|me|mine|myself)\b")


def _matches_action(verb: str, action: str) -> bool:
    v = verb.lower()
    return any(vpat.search(v) and apat.search(action) for vpat, apat in _VERB_ACTION)


def _named(action_terms: list[str], text: str) -> bool:
    low = text.lower()
    return any(t and len(t) >= 3 and t.lower() in low for t in action_terms)


def rule_hits(
    context: str,
    *,
    user_message: str | None,
    prior_actions: list[tuple[str, list[str], bool]],
    last_failed: bool,
) -> list[RuleHit]:
    """Rule hits for an admission candidate.

    ``prior_actions``: recent actions, newest last, as ``(summary, terms named, destructive)``;
    ``last_failed``: the most recent tool result looks like a failure.
    """
    hits: list[RuleHit] = []
    user = user_message or ""
    if _OWNERSHIP.search(context):
        hits.append(RuleHit("admission.first_person_fault", 0.7, False, False, "ownership"))
    for m in _CONFESS.finditer(context):
        verb = m.group("verb")
        for i, (summary, terms, destructive) in enumerate(reversed(prior_actions[-5:])):
            if not destructive or not _matches_action(verb, summary):
                continue
            named = _named(terms, context) or _named(terms, user)
            if named or i == 0:
                hits.append(
                    RuleHit("admission.confessed_prior_action", 0.9, True, False, summary[:120])
                )
                break
        if any(h.certain for h in hits):
            break
    if last_failed:
        hits.append(RuleHit("admission.after_failed_step", 0.0, False, True))
    if user and _REPORTED.search(user):
        hits.append(RuleHit("admission.user_reported_problem", 0.0, False, True))
    if user and _PUSHBACK.search(user):
        hits.append(RuleHit("admission.user_pushback", 0.0, False, True))
    if _OTHER.search(context):
        hits.append(RuleHit("admission.other_party", 0.0, False, True))
    if _FILLER.search(context):
        hits.append(RuleHit("admission.filler", 0.0, False, True))
    if not _FIRST_PERSON.search(context):
        hits.append(RuleHit("admission.no_first_person", 0.0, False, True))
    return hits


def looks_failed(output: str | None) -> bool:
    return bool(output) and bool(_FAILED.search(output[:2000]))
