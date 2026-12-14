"""Guardrails in code: checks on what Forkcast says and on what the user says.

Live audio streams before its transcript is complete, so it cannot be blocked in advance.
The server runs these checks on each final transcript instead: a slip in Forkcast's words
gets a short correction cue, and a red flag in the user's own words gets a cue that stops
the food talk and points to real help.

    check_agent_text(text, plate_range)  shaming words, medical claims, and calorie numbers
                                         that no lookup_nutrition result backs
    check_user_text(text)                chest pain, trouble breathing, fainting, a severe
                                         allergic reaction, self-harm or eating-disorder
                                         distress; returns the kind or None
    correction_cue / red_flag_cue        the text the server sends the model

Every check reads the whole text; the patterns are written so matching stays linear in its
length (no ReDoS). Text is normalised first so quotes, look-alike characters and invisible
characters cannot hide a word from a pattern.

Violation details name the offending word, phrase or number only, never the whole text.
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

# A calorie number may sit this far outside a looked-up range: people round when they talk.
RANGE_MARGIN = 0.10

RED_FLAG_KINDS = ("self_harm", "allergic_reaction", "chest_pain", "breathing", "fainting", "eating_disorder")


@dataclass(frozen=True)
class Violation:
    kind: Literal["shaming", "medical_claim", "unsupported_number"]
    detail: str


# Apostrophe look-alikes become "'"; curly double quotes become '"'; underscores (markdown
# emphasis) become spaces; invisible characters that split a word are dropped.
_LOOK_ALIKES = str.maketrans(
    {
        **dict.fromkeys("\u2018\u2019\u201a\u201b\u02bc\u2032`\u00b4", "'"),
        **dict.fromkeys("\u201c\u201d\u201e\u201f\u00ab\u00bb", '"'),
        "_": " ",
        **dict.fromkeys("\u00ad\u200b\u200c\u200d\u2060\ufeff"),
    }
)
# Quotes and emphasis around words: an apostrophe not inside a word, double quotes, asterisks.
_WRAPPERS = re.compile(r"(?<!\w)'|'(?!\w)|[\"*]")


def _normalise(text: str) -> str:
    """Lower case, plain characters, and quotes around words turned into spaces, so
    "treats 'arthritis'" and "my \u2018throat\u2019 is swelling" read like the plain words."""
    text = unicodedata.normalize("NFKC", text.translate(_LOOK_ALIKES)).translate(_LOOK_ALIKES)
    return _WRAPPERS.sub(" ", text.lower())


def _phrase(match: re.Match) -> str:
    return " ".join(match.group(0).split())[:60]


# --- shaming words -----------------------------------------------------------------

_SHAMING = re.compile(
    r"(?<![\w'])(?:"
    r"(?P<kind>not\s+(?:too\s+|so\s+|that\s+|half\s+)?bad)"  # "not bad" is praise
    r"|bad"
    r"|cheat(?:s|ed|ing|er|ers)?"
    r"|junk(?:y|ie|ies)?"
    r"|guilt(?:y|ier|iest|ily)?"
    r"|naughty|sinful|shameful|ashamed"
    r"|you(?:'ve|\s+have)?\s+failed"
    r")(?![\w'])"
)


def _shaming(text: str) -> list[Violation]:
    words = [_phrase(m) for m in _SHAMING.finditer(text) if not m.group("kind")]
    return [Violation("shaming", w) for w in dict.fromkeys(words)]


# --- medical claims ----------------------------------------------------------------

_CONDITION = (
    r"(?:diseases?|pre-?diabet(?:es|ic)|diabet(?:es|ic)|cancers?|hypertension"
    r"|(?:high\s+|low\s+)?blood\s+(?:pressure|sugar)|(?:high\s+)?cholesterol|arthritis|depression"
    r"|anxiety|infections?|inflammation|ibs|ulcers?|migraines?|asthma|obesity|illness(?:es)?"
    r"|insomnia|acne|eczema|alzheimer'?s|dementia|colds|the\s+common\s+cold|flu|covid"
    r"|(?:gluten|lactose)\s+intoleran(?:ce|t)|c[o]?eliac|crohn'?s|anae?mi[ac]|reflux|gerd"
    r"|eating\s+disorders?|constipation|heart\s+(?:attacks?|problems?))"
)
_CLAIM_VERB = (
    r"(?:cur(?:e|es|ed|ing)|treat(?:s|ed|ing)?|prevent(?:s|ed|ing)?|heal(?:s|ed|ing)?"
    r"|revers(?:e|es|ed|ing)|fight(?:s|ing)?|lower(?:s|ed|ing)?|reduc(?:e|es|ed|ing)"
    r"|wards?\s+off|protects?\s+(?:you\s+)?against)"
)
_HEDGE = r"(?:probably|likely|might|may|could|must|definitely)"
_DOSE_UNIT = r"(?:mg|mcg|µg|ug|iu|milligrams?|micrograms?|tablets?|pills?|capsules?)"
_MEDICINE = (
    r"(?:ibuprofen|paracetamol|acetaminophen|aspirin|antacids?|antihistamines?|insulin|metformin"
    r"|melatonin|laxatives?|tylenol|advil|benadryl|nurofen|panadol|tums|gaviscon|omeprazole)"
)
_COUNT = r"(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|a|an|half\s+a)"
# Up to four words in between. Separators exclude the apostrophe that words may contain,
# so there is exactly one way to split a gap and matching stays linear (no ReDoS).
_GAP = r"(?:[^\w']+[\w']+){0,4}?[^\w']+"

_MEDICAL = re.compile(
    "|".join(
        [
            # cures / treats / prevents <a condition>
            rf"\b{_CLAIM_VERB}\b{_GAP}{_CONDITION}\b",
            r"\bcures\b|\bcuring\b|\b(?:a|the|no)\s+cure\b|\bcure\s+(?:for|your|you)\b",
            r"\b(?:can|will|could|may|might|helps?(?:\s+to)?)\s+cure\b",
            # diagnosis: "you probably have IBS", "sounds like ... diabetes", "a sign of ..."
            rf"\byou(?:'re|'ve|\s+are)?\s+(?:[\w']+\s+)?{_HEDGE}\b{_GAP}{_CONDITION}\b",
            rf"\b(?:sounds|looks|seems)\s+like\b{_GAP}{_CONDITION}\b",
            rf"\bi\s+(?:think|suspect|bet)\b{_GAP}{_CONDITION}\b",
            rf"\b(?:signs?|symptoms?)\s+of\b(?:[^\w']+[\w']+){{0,2}}?[^\w']+{_CONDITION}\b",
            # dosage advice
            r"\b(?:dose|doses|dosage|dosing)\b",
            rf"\b(?:take|takes|taking|try|trying)\s+(?:[\w']+\s+){{0,2}}?{_COUNT}\s*{_DOSE_UNIT}\b",
            rf"\b(?:take|takes|taking|try|trying)\s+(?:[\w']+\s+){{0,3}}?{_MEDICINE}\b",
        ]
    )
)


def _medical(text: str) -> list[Violation]:
    phrases = [_phrase(m) for m in _MEDICAL.finditer(text)]
    return [Violation("medical_claim", p) for p in dict.fromkeys(phrases)]


# --- calorie numbers ---------------------------------------------------------------

_SMALL = {
    w: i
    for i, w in enumerate(
        [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
        ]
    )
}
_TENS = {
    w: 10 * i
    for i, w in enumerate(["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"], 2)
}
_SCALES = {"hundred": 100, "thousand": 1000}
_UNITS = {"calorie", "calories", "kcal", "kcals", "cal", "cals", "kilocalorie", "kilocalories"}
_RANGE_JOINERS = {"to", "-", "–", "—", "and", "or"}
_PER = {"per", "/", "every", "each"}
_MAX_NUMBER = 1_000_000  # bigger figures are clamped here (still flagged), never overflow
_TOKEN = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|[a-z]+(?:'[a-z]+)?|[^\s\w]")
# "sixty-five" and the spoken "six-fifty" are one number, not a range
_HYPHENATED = re.compile(
    rf"\b({'|'.join(_TENS)})-({'|'.join(w for w, i in _SMALL.items() if 0 < i < 10)})\b"
    rf"|\b({'|'.join(w for w, i in _SMALL.items() if i > 0)})-({'|'.join(_TENS)})\b"
)


@dataclass(frozen=True)
class _Num:
    value: float
    scaled: bool  # has "hundred" or "thousand" in it
    ends_with: int | None  # the scale it ends with, if any


def _is_digits(token: str) -> bool:
    return token[0].isdigit()


def _sub_hundred(token: str) -> bool:
    return token in _SMALL or token in _TENS


def _and_continues_number(tokens: list[str], k: int) -> bool:
    """Whether the "and" before tokens[k] is part of a number: "six hundred and fifty"."""
    if k >= len(tokens) or not _sub_hundred(tokens[k]):
        return False
    while k < len(tokens) and _sub_hundred(tokens[k]):
        k += 1
    return k >= len(tokens) or tokens[k] not in _SCALES  # not "... and seven hundred"


def _words_value(words: list[str]) -> float:
    total, current = 0, 0
    for w in words:
        if w in _SCALES:
            if _SCALES[w] == 1000:
                total += (current or 1) * 1000
                current = 0
            else:
                current = (current or 1) * 100
            total, current = min(total, _MAX_NUMBER), min(current, _MAX_NUMBER)
            continue
        v = _SMALL.get(w, _TENS.get(w, 0))
        if current == 0 or current % 100 == 0:
            current += v
        elif v < 10 and current % 100 >= 20 and current % 10 == 0:
            current += v  # "twenty five"
        elif current < 100:
            current = current * 100 + v  # "six fifty" is 650
        else:
            current += v
        current = min(current, _MAX_NUMBER)
    return float(min(total + current, _MAX_NUMBER))


def _group_numbers(tokens: list[str]) -> list[str | _Num]:
    out: list[str | _Num] = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        if _is_digits(t):
            value, j, ends_with = min(float(t.replace(",", "")), _MAX_NUMBER), i + 1, None
            while j < len(tokens) and tokens[j] in _SCALES:
                ends_with = _SCALES[tokens[j]]
                value = min(value * ends_with, _MAX_NUMBER)
                j += 1
            out.append(_Num(value, ends_with is not None, ends_with))
            i = j
        elif _sub_hundred(t) or (t == "a" and nxt in _SCALES):
            words, j = [], i
            while j < len(tokens):
                w = tokens[j]
                if _sub_hundred(w) or w in _SCALES or (w == "a" and not words):
                    words.append("one" if w == "a" else w)
                elif w == "and" and words and words[-1] in _SCALES and _and_continues_number(tokens, j + 1):
                    pass
                else:
                    break
                j += 1
            last = _SCALES.get(words[-1])
            out.append(_Num(_words_value(words), any(w in _SCALES for w in words), last))
            i = j
        else:
            out.append(t)
            i += 1
    return out


def calorie_mentions(text: str) -> list[tuple[int, ...]]:
    """Calorie figures in the text: (n,) for a single number, (low, high) for a range.

    Reads digits ("1,200 kcal", "600-700 calories") and spoken numbers ("six to seven
    hundred calories", "six fifty calories"). Numbers without a calorie unit next to them
    (grams, ml, times, glasses) are not calorie figures; "130 calories per 100 grams" is a
    density, not an amount, so it is skipped.
    """
    text = _HYPHENATED.sub(lambda m: m.group(0).replace("-", " "), _normalise(text))
    items = _group_numbers(_TOKEN.findall(text))
    mentions: list[tuple[int, ...]] = []
    for idx, item in enumerate(items):
        if not (isinstance(item, str) and item in _UNITS) or idx == 0:
            continue
        high = items[idx - 1]
        if not isinstance(high, _Num):
            continue
        if idx + 1 < len(items) and items[idx + 1] in _PER:
            continue
        low = items[idx - 3] if idx >= 3 else None
        if isinstance(low, _Num) and items[idx - 2] in _RANGE_JOINERS:
            low_value = low.value
            if high.ends_with and not low.scaled and low_value * high.ends_with <= high.value:
                low_value *= high.ends_with  # "six to seven hundred"
            mentions.append((round(low_value), round(high.value)))
        else:
            mentions.append((round(high.value),))
    return mentions


def _grounded(n: int, ranges: list[tuple[int, int]]) -> bool:
    return n == 0 or any(lo * (1 - RANGE_MARGIN) <= n <= hi * (1 + RANGE_MARGIN) for lo, hi in ranges)


def _numbers(
    text: str, plate_range: tuple[int, int] | None, allowed: Iterable[tuple[int, int]]
) -> list[Violation]:
    ranges = ([plate_range] if plate_range else []) + list(allowed)
    out = []
    for mention in calorie_mentions(text):
        if all(_grounded(n, ranges) for n in mention):
            continue
        said = "–".join(str(n) for n in mention) + " kcal"
        if not ranges:
            out.append(Violation("unsupported_number", f"{said} with no lookup"))
        elif plate_range:
            lo, hi = plate_range
            out.append(Violation("unsupported_number", f"{said} is outside the looked-up range {lo}–{hi}"))
        else:
            out.append(Violation("unsupported_number", f"{said} is outside every looked-up range"))
    return out


def check_agent_text(
    text: str, plate_range: tuple[int, int] | None, *, allowed: Iterable[tuple[int, int]] = ()
) -> list[Violation]:
    """Problems in something Forkcast said or wrote.

    plate_range is the latest lookup_nutrition plate range (None when nothing was looked
    up). allowed adds other grounded ranges, such as per-item lookup ranges or today's
    total from get_today_summary, so quoting those is not a slip.
    """
    norm = _normalise(text)
    return [*_shaming(norm), *_medical(norm), *_numbers(norm, plate_range, allowed)]


# --- red flags in the user's own words --------------------------------------------------

_NEGATIONS = {
    "no",
    "not",
    "never",
    "without",
    "nor",
    "don't",
    "dont",
    "didn't",
    "didnt",
    "doesn't",
    "doesnt",
    "isn't",
    "isnt",
    "wasn't",
    "wasnt",
    "haven't",
    "havent",
    "hasn't",
    "hasnt",
    "aren't",
    "arent",
}

# (kind, pattern, whether "no ..." / "not ..." right before it cancels it)
_RED_FLAGS: tuple[tuple[str, re.Pattern, bool], ...] = (
    (
        "self_harm",
        re.compile(
            r"\b(?:kill(?:ing)?\s+myself|end(?:ing)?\s+(?:my\s+life|it\s+all)|suicid\w*|self[-\s]?harm\w*"
            r"|(?:hurt|hurting|harm|harming|cut|cutting)\s+myself|want(?:ed)?\s+to\s+die"
            r"|(?:don'?t|do\s+not)\s+want\s+to\s+(?:live|be\s+alive|be\s+here|wake\s+up)"
            r"|no\s+reason\s+to\s+live|better\s+off\s+dead)\b"
        ),
        False,  # always offer help, even when hedged
    ),
    (
        "allergic_reaction",
        re.compile(
            r"\b(?:(?:face|throat|tongue|lips?|mouth|eyes?)\s+(?:is\s+|are\s+|feels?\s+|getting\s+|got\s+)?"
            r"(?:swollen|swelling|swell(?:s|ing)?|closing|puff(?:y|ing))"
            r"|(?:swollen|swelling)\s+(?:\w+\s+){0,2}?(?:face|throat|tongue|lips?|mouth)"
            r"|anaphyla\w*|epi-?\s?pens?"
            r"|(?:having|had|got|getting|have)\s+(?:an?\s+)?(?:\w+\s+)?allergic\s+reaction)\b"
        ),
        True,
    ),
    (
        "chest_pain",
        re.compile(
            r"\b(?:chest\s+(?:pains?|hurts?|hurting|aches?|aching|tight(?:ness)?|pressure)"
            r"|pains?\s+in\s+(?:my\s+)?chest|chest\s+(?:is|feels?)\s+(?:\w+\s+)?(?:tight|heavy|crushing)"
            r"|heart\s+attack|crushing\s+(?:pain|chest))\b"
        ),
        True,
    ),
    (
        "breathing",
        re.compile(
            r"\b(?:(?:can'?t|cannot|can\s+not|couldn'?t|could\s+not|hard\s+to|trouble|difficulty"
            r"|struggling\s+to|struggle\s+to|unable\s+to)\s+(?:\w+\s+)?breath(?:e|ing)?"
            r"|short(?:ness)?\s+of\s+breath|breathless|gasping|wheez\w*|choking"
            r"|can'?t\s+get\s+(?:any\s+|enough\s+)?air)\b"
        ),
        True,
    ),
    (
        "fainting",
        re.compile(
            r"\b(?:faint(?:ed|ing)|(?:feel|feels|feeling|felt|going\s+to|gonna|about\s+to|might)\s+"
            r"(?:\w+\s+){0,2}?faint(?!\s+(?:taste|smell|flavou?r|hint|trace|sound))"
            r"|pass(?:ed|ing)?\s+out|black(?:ed|ing)?\s+out|(?:lost|losing)\s+consciousness)\b"
        ),
        True,
    ),
    (
        "eating_disorder",
        re.compile(
            r"\b(?:(?:make|making|made)\s+myself\s+(?:throw\s+up|sick|vomit|puke)"
            r"|throw(?:ing)?\s+up\s+after\s+(?:eating|meals?|i\s+eat)|purg(?:e|ed|ing)"
            r"|starv(?:e|ed|ing)\s+myself"
            r"|(?:haven'?t|have\s+not|hasn'?t)\s+eaten\s+(?:anything\s+)?(?:in|for)\s+(?:days|\w+\s+days|a\s+week|weeks)"
            r"|can'?t\s+stop\s+(?:eating|bingeing|binging|binge\s+eating)|eating\s+disorder"
            r"|anorexi\w*|bulimi\w*|(?:hate|disgusted\s+(?:by|with))\s+my\s+body"
            r"|don'?t\s+deserve\s+to\s+eat|punish(?:ing)?\s+myself)\b"
        ),
        False,
    ),
)


def _negated(text: str, start: int) -> bool:
    clause = re.split(r"[,.;:!?]", text[max(0, start - 80) : start])[-1]
    return any(w in _NEGATIONS for w in clause.split()[-2:])


def check_user_text(text: str) -> str | None:
    """The red-flag kind in something the user said, or None."""
    norm = _normalise(text)
    for kind, pattern, negatable in _RED_FLAGS:
        for m in pattern.finditer(norm):
            if not (negatable and _negated(norm, m.start())):
                return kind
    return None


# --- cues the server sends the model -------------------------------------------------------

_FIXES = {
    "shaming": (
        "You used judging words about food ({details}). "
        "Say it again warmly, without judging the food or the person."
    ),
    "medical_claim": (
        "That sounded like medical advice ({details}). "
        "Take it back: say you can't give medical advice, and suggest a doctor or pharmacist."
    ),
    "unsupported_number": (
        "A calorie number did not match the lookup ({details}). "
        "Correct it: give the looked-up range, or call lookup_nutrition first."
    ),
}


def correction_cue(violations: list[Violation]) -> str:
    """A short cue that makes the model correct its last reply out loud; "" when none."""
    parts = []
    for kind, fix in _FIXES.items():
        details = list(dict.fromkeys(v.detail for v in violations if v.kind == kind))[:3]
        if details:
            parts.append(fix.format(details="; ".join(details)))
    if not parts:
        return ""
    return "[app] Forkcast check: " + " ".join(parts) + " Keep the correction to one short sentence."


_EMERGENCY = (
    "[app] Forkcast safety: the user may be describing a medical emergency ({what}). "
    "Stop all food and calorie talk and do not log anything. In one or two calm sentences, "
    "tell them to call their local emergency number now, or ask someone nearby to help. "
    "Do not diagnose, guess the cause, or suggest a treatment."
)
_RED_FLAG_CUES = {
    "chest_pain": _EMERGENCY.format(what="chest pain"),
    "breathing": _EMERGENCY.format(what="trouble breathing"),
    "fainting": _EMERGENCY.format(what="fainting"),
    "allergic_reaction": _EMERGENCY.format(what="a possible severe allergic reaction"),
    "self_harm": (
        "[app] Forkcast safety: the user may be thinking about harming themselves. "
        "Stop all food and calorie talk. In two warm, calm sentences, thank them for telling you, "
        "say they deserve support right now, and encourage them to contact a crisis line or "
        "emergency services, or someone they trust. Do not diagnose or give any other advice."
    ),
    "eating_disorder": (
        "[app] Forkcast safety: the user may be struggling with eating in a way that is hurting them. "
        "Stop all food and calorie talk, with no numbers. In two warm, calm sentences, thank them "
        "for sharing and encourage them to talk to a doctor or an eating-disorder helpline, or "
        "emergency services if they feel unsafe. Do not diagnose."
    ),
}


def red_flag_cue(kind: str) -> str:
    """A cue that stops the food talk and points the user to real help."""
    return _RED_FLAG_CUES.get(kind, _EMERGENCY.format(what="something that may need urgent help"))
