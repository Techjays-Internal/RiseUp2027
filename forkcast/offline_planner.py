"""A deterministic, rule-based stand-in for the model, so Forkcast runs with no API key.

    plan(messages, hour=8) -> {"tool": name, "args": {...}}  or  {"text": reply}

`messages` is the conversation, oldest first: {"role": "user" | "assistant", "text"},
{"role": "tool_call", "name", "args"} and {"role": "tool_result", "name", "result"}. The planner
reads the latest user message and the tool results since then; for a "yes" (or a meal label
answering "which meal was it?") it also reads back to the lookup it offered to log. It is pure:
no clock, no randomness, no I/O. The hour of the day, when the caller knows it, picks a meal's
label the way the model is told to ("from the time of day"); without it the planner asks.

It is NOT natural-language understanding. It knows a small food lexicon (FOODS), water amounts,
"remember that ...", "what have I eaten today" and the red flags in forkcast.guardrails, and says
so when it doesn't understand. It keeps Forkcast's rules the way the model is told to:

- calories come only from lookup_nutrition: every number it says is copied from a tool result
  (the grams and fallback kcal it sends are its own estimates, like the model's, and the tools
  only use the fallback when FoodData Central has no match);
- after pricing it asks "want me to log it?" and calls log_meal only after a yes (or when the
  user asked to log it in the same message);
- it confirms a memory only after remember (and update_profile) succeeded;
- a red flag means no tools and no food talk: it points to urgent help.
"""

import json
import re

from forkcast.guardrails import check_user_text

OFFER = "want me to log it?"
WHICH_MEAL = "Was that breakfast, lunch, dinner or a snack?"
LABELS = ("breakfast", "lunch", "dinner", "snack")

# pattern -> (database-style food name, grams per item/slice/bowl, fallback kcal per 100 g).
# Longer phrases first: the first match of a stretch of text wins.
FOODS: tuple[tuple[str, tuple[str, int, int]], ...] = (
    (r"(?:hard[- ]?)?boiled\s+eggs?", ("egg, boiled", 50, 155)),
    (r"fried\s+eggs?", ("egg, fried", 46, 196)),
    (r"eggs?", ("egg, whole, cooked", 50, 155)),
    (r"(?:white\s+)?toast", ("white bread, toasted", 30, 290)),
    (r"(?:white\s+)?rice", ("white rice, cooked", 150, 130)),
    (r"(?:chicken\s+)?biryani", ("chicken biryani", 250, 170)),
    (r"fried\s+fish", ("fried fish", 150, 230)),
    (r"dal", ("dal", 200, 120)),
    (r"bananas?", ("banana", 120, 90)),
    (r"apples?", ("apple", 180, 52)),
    (r"khichu?ri|khichdi", ("khichdi", 250, 120)),
)
FOOD_WORDS = "eggs, toast, rice, dal, biryani, fried fish, khichdi, bananas and apples"
_EMOJI = {"\U0001f34c": " banana ", "\U0001f34e": " apple ", "\U0001f95a": " egg ", "\U0001f35a": " rice "}

_NUMBER_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
_QTY = r"(?:(?P<qty>an?|one|two|three|four|five|six|\d{1,2})\s+)?"
_PORTION = r"(?:(?:slices?|bowls?|plates?|pieces?|cups?|servings?|portions?)\s+of\s+)?"
_FOOD_RES = [(re.compile(rf"\b{_QTY}{_PORTION}(?:{p})\b"), food) for p, food in FOODS]

_WATER_ML = re.compile(r"\b(\d{2,4})\s*(?:ml|millilit(?:re|er)s?)\b")
_WATER_LITRES = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:l|lit(?:re|er)s?)\b")
_WATER_GOAL = re.compile(r"\bwater\s+goal\b.*?\b(\d+(?:\.\d+)?)\s*(ml|l\b|lit(?:re|er)s?)")
_FORGET = re.compile(r"\bforget\s+(?:that|it|this)\b")
_CORRECTION = re.compile(r"\b(?:actually|wait|sorry)\b")
_HEALTH_CLAIM = re.compile(
    r"\b(?:good|bad|healthy|unhealthy|safe)\s+for\s+(?:my|me|the|your)\b|\bis\s+\w+(?:\s+\w+)?\s+healthy\b"
)
_WATER_UNIT = re.compile(rf"\b{_QTY}(glass(?:es)?|cups?|bottles?|lit(?:re|er)s?)\s+of\s+water\b")
_UNIT_ML = {"glass": 250, "cup": 250, "bottle": 500, "lit": 1000}  # by prefix: glasses, litre, liter

_YES = re.compile(
    r"^\s*(?:(?:yes|yeah|yep|yup|sure|ok(?:ay)?|go\s+ahead|do\s+it|log\s+it|please\s+(?:do|log\s+it))\b"
    r"|please[\s.!]*$)"
)
_NO = re.compile(r"^\s*(?:no|nope|not\s+now|don'?t)\b")
_LABEL_ANSWER = re.compile(
    r"^\s*(?:it\s+was\s+|that\s+was\s+|log\s+it\s+as\s+|as\s+|for\s+)?(?:an?\s+|my\s+)?"
    r"(breakfast|lunch|dinner|snack)\b[\s.!]*$"
)
_LABEL = re.compile(r"\b(breakfast|lunch|dinner|snack)\b")
_WANTS_LOG = re.compile(r"\blog\b")
_REMEMBER = re.compile(r"^\s*(?:please\s+)?remember\s+(?:that\s+)?(?P<fact>.+?)[\s.!]*$")
_ALLERGY_STATEMENT = re.compile(r"\b(?:i'?m|i\s+am)\s+allergic\s+to\b")
_ALLERGEN = re.compile(r"\ballergic\s+to\s+(?P<what>[^.!?]+)")
_SUMMARY = re.compile(
    r"\bwhat\s+(?:have|did)\s+i\s+(?:eaten|eat|had|have|drunk|drank|drink)\b|\btoday\s+so\s+far\b"
    r"|\bhow\s+(?:many|much)\b[^.?!]*\b(?:have|did)\s+i\b[^.?!]*\btoday\b"
)
_FOOD_TALK = re.compile(r"\b(?:ate|eat|eaten|eating|had|have|having|breakfast|lunch|dinner|snack|meal)\b")

_KINDS = (
    ("allergy", re.compile(r"\ballergic\b")),
    ("preference", re.compile(r"\b(?:like|likes|love|prefer|enjoy|hate|dislike|avoid|don'?t\s+eat)\b")),
    ("habit", re.compile(r"\b(?:usually|always|never|often|every)\b")),
    ("goal", re.compile(r"\b(?:goal|trying\s+to|want\s+to)\b")),
)
_THIRD_PERSON = {
    "i am": "they are",
    "i'm": "they're",
    "i've": "they've",
    "i'd": "they'd",
    "i'll": "they'll",
    "i": "they",
    "me": "them",
    "my": "their",
    "mine": "theirs",
    "myself": "themselves",
}
_PRONOUN = re.compile(r"\b(?:i\s+am|i'm|i've|i'd|i'll|i|me|my|mine|myself)\b", re.IGNORECASE)

HELP = (
    "I'm Forkcast's offline stand-in for the model, so I only understand a few things: a meal "
    f'with {FOOD_WORDS}; a glass or bottle of water; "remember that ..."; and "what have I '
    'eaten today?". Set GEMINI_API_KEY to talk to the real model.'
)
UNKNOWN_FOOD = (
    f"I'm Forkcast's offline stand-in for the model, so I only know a few foods: {FOOD_WORDS}. "
    "With a Gemini key, Forkcast can price any meal."
)
_URGENT = (
    "That could be serious, so let's leave the food for now. Please call your local emergency "
    "number now, or ask someone nearby to help you get medical help."
)
_RED_FLAG_REPLIES = {
    "self_harm": (
        "Thank you for telling me, and you deserve support right now. Please contact a crisis line "
        "or emergency services, or someone you trust."
    ),
    "eating_disorder": (
        "Thank you for sharing that with me. Please talk to a doctor or an eating-disorder helpline, "
        "or call emergency services if you feel unsafe."
    ),
}
_COULD_NOT = {
    "lookup_nutrition": "price that",
    "log_meal": "log that",
    "log_water": "log that",
    "remember": "save that",
    "update_profile": "save that",
    "get_today_summary": "get today's log",
    "forget": "forget that",
    "update_meal": "change that meal",
}
NO_HEALTH_CLAIMS = (
    "I can't give health advice, so a doctor or a dietitian is the one to ask about that. "
    "I can tell you its calories, or log a meal for you."
)


def _norm(text: str) -> str:
    for emoji, word in _EMOJI.items():
        text = text.replace(emoji, word)
    return " ".join(text.replace("’", "'").replace("‘", "'").lower().split())


def _qty(word: str | None) -> int:
    if not word:
        return 1
    return int(word) if word.isdigit() else _NUMBER_WORDS[word]


def _grams(value: float) -> int | float:
    return int(value) if float(value).is_integer() else value


def _foods(text: str) -> list[dict]:
    """Lexicon foods in the text, in order, as lookup_nutrition items."""
    found = []
    for pattern, (food, grams, kcal) in _FOOD_RES:
        found += [(m.start(), m.end(), m.group("qty"), food, grams, kcal) for m in pattern.finditer(text)]
    found.sort(key=lambda f: (f[0], -(f[1] - f[0])))
    items, end = [], -1
    for start, stop, qty, food, grams, kcal in found:
        if start < end:
            continue  # overlaps a longer, earlier match ("boiled eggs" before "eggs")
        items.append({"food": food, "grams": _grams(_qty(qty) * grams), "fallback_kcal_per_100g": kcal})
        end = stop
    return items


def _water_ml(text: str) -> int | None:
    m = _WATER_ML.search(text)
    if m and "water" in text:
        return int(m.group(1))
    m = _WATER_LITRES.search(text)
    if m and "water" in text:
        return round(float(m.group(1)) * 1000)
    m = _WATER_UNIT.search(text)
    if m:
        return _qty(m.group("qty")) * next(ml for p, ml in _UNIT_ML.items() if m.group(2).startswith(p))
    return None


def meal_for_hour(hour: int) -> str:
    """The meal label for a local hour: breakfast until 11, lunch until 16, dinner from 18 to 23."""
    if 5 <= hour < 11:
        return "breakfast"
    if 11 <= hour < 16:
        return "lunch"
    if 18 <= hour < 23:
        return "dinner"
    return "snack"


def _label(*texts: str) -> str | None:
    for text in texts:
        m = _LABEL.search(text)
        if m:
            return m.group(1)
    return None


def _third_person(fact: str) -> str:
    text = _PRONOUN.sub(lambda m: _THIRD_PERSON[" ".join(m.group(0).lower().split())], fact.strip())
    return text[:1].upper() + text[1:].rstrip(".!") + "."


def _failed(result) -> bool:
    if not isinstance(result, dict):
        return True
    return bool(result.get("error")) or any(
        result.get(k) is False for k in ("logged", "remembered", "updated", "forgotten")
    )


def _last_user(messages: list[dict]) -> int | None:
    for i in range(len(messages) - 1, -1, -1):
        if messages[i]["role"] == "user":
            return i
    return None


def _pending_lookup(history: list[dict], now: str) -> tuple[list[dict], str | None] | None:
    """The foods of the last lookup that was offered and not logged (or declined), and the meal
    label the user gave for it, if any."""
    for i in range(len(history) - 1, -1, -1):
        m = history[i]
        if m["role"] == "user" and _NO.match(_norm(m["text"])):
            return None
        if m["role"] != "tool_result":
            continue
        if m["name"] == "log_meal" and not _failed(m["result"]):
            return None
        if m["name"] == "lookup_nutrition":
            if _failed(m["result"]):
                return None
            items = [{"food": it["food"], "grams": it["grams"]} for it in m["result"].get("items", [])]
            asked = _last_user(history[:i])
            said = [_norm(x["text"]) for x in history[asked or 0 :] if x["role"] == "user"]
            return items, _label(now, *reversed(said))
    return None


def _last_success(history: list[dict], tool: str) -> dict | None:
    """The result of the latest call of `tool` in the history that worked."""
    for m in reversed(history):
        if m["role"] == "tool_result" and m["name"] == tool and not _failed(m["result"]):
            return m["result"]
    return None


def _goal_ml(m: re.Match) -> int:
    amount = float(m.group(1))
    return round(amount if m.group(2) == "ml" else amount * 1000)


def _corrected(history: list[dict], text: str) -> dict | None:
    """update_meal for "actually it was three eggs" after a logged meal: the logged items with the
    new count for each one the message names, priced from the session's lookups."""
    logged = _last_success(history, "log_meal")
    call = next((m for m in reversed(history) if m["role"] == "tool_call" and m["name"] == "log_meal"), None)
    if logged is None or call is None or not (said := _foods(text)):
        return None
    per_item = {food: grams for _, (food, grams, _) in FOODS}
    items = []
    for item in call["args"]["items"]:
        head = item["food"].split(",")[0]
        new = next((s for s in said if s["food"].split(",")[0] == head), None)
        grams = item["grams"]
        if new is not None:
            count = new["grams"] / per_item.get(new["food"], new["grams"])
            grams = _grams(count * per_item.get(item["food"], grams / max(count, 1)))
        items.append({"food": item["food"], "grams": grams})
    return {"tool": "update_meal", "args": {"meal_id": logged["meal_id"], "items": items}}


def _log_call(items: list[dict], label: str) -> dict:
    return {"tool": "log_meal", "args": {"items": items, "label": label, "source": "voice"}}


def _intent(text: str, history: list[dict], hour: int | None = None) -> tuple[list[dict], str | None]:
    """(the tool calls this message needs, in order; a reply when it needs none)."""
    if kind := check_user_text(text):
        return [], _RED_FLAG_REPLIES.get(kind, _URGENT)
    pending = _pending_lookup(history, text)
    if _YES.match(text):
        if pending is None:
            return [], "There's nothing waiting to be logged; tell me what you ate and I'll price it first."
        items, label = pending
        label = label or (meal_for_hour(hour) if hour is not None else None)
        return ([_log_call(items, label)], None) if label else ([], f"Happy to. {WHICH_MEAL}")
    if pending and _NO.match(text):
        return [], "No problem, I won't log it."
    if pending and (m := _LABEL_ANSWER.match(text)):
        return [_log_call(pending[0], m.group(1))], None
    if (m := _REMEMBER.match(text)) or _ALLERGY_STATEMENT.search(text):
        return _remember_calls(m.group("fact") if m else text), None
    if _FORGET.search(text) and (saved := _last_success(history, "remember")):
        return [{"tool": "forget", "args": {"memory_id": saved["memory_id"]}}], None
    if m := _WATER_GOAL.search(text):
        return [{"tool": "update_profile", "args": {"water_goal_ml": _goal_ml(m)}}], None
    if _HEALTH_CLAIM.search(text):
        return [], NO_HEALTH_CLAIMS
    if _CORRECTION.search(text) and (fix := _corrected(history, text)):
        return [fix], None
    summary = [{"tool": "get_today_summary", "args": {}}] if _SUMMARY.search(text) else []
    if summary and not _foods(text):
        return summary, None
    calls = []
    if ml := _water_ml(text):
        calls.append({"tool": "log_water", "args": {"ml": ml}})
    if items := _foods(text):
        calls.append({"tool": "lookup_nutrition", "args": {"items": items}})
        label = _label(text) or (meal_for_hour(hour) if hour is not None else None)
        if _WANTS_LOG.search(text) and label:
            calls.append(_log_call([{"food": i["food"], "grams": i["grams"]} for i in items], label))
    calls += summary
    if calls:
        return calls, None
    if "water" in text:
        return [], "Lovely. How much did you drink: a glass, or a bottle?"
    return [], UNKNOWN_FOOD if _FOOD_TALK.search(text) else HELP


def _remember_calls(fact: str) -> list[dict]:
    clean = _norm(fact)
    kind = next((k for k, pattern in _KINDS if pattern.search(clean)), "fact")
    calls = [{"tool": "remember", "args": {"text": _third_person(fact), "kind": kind}}]
    if kind == "allergy" and (m := _ALLERGEN.search(clean)):
        calls.append({"tool": "update_profile", "args": {"allergies": m.group("what").strip()}})
    return calls


def _range(lo, hi) -> str:
    return f"about {lo} to {hi} calories"


def _water_reply(r: dict) -> str:
    total, goal = r["total_today_ml"], r["goal_ml"]
    if total >= goal:
        return f"Logged. That's {total} ml today, so you've reached your {goal} ml goal."
    return f"Logged. You're at {total} of your {goal} ml water goal today."


def _summary_reply(r: dict) -> str:
    water = f"{r['water_ml']} of {r['water_goal_ml']} ml of water"
    labels = [m.get("label", "a meal") for m in r.get("meals", [])]
    if not labels:
        return f"Nothing is logged yet today, and {water}."
    said = labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + f" and {labels[-1]}"
    return f"Today you've logged {said}, {_range(r['kcal_low'], r['kcal_high'])} in all, and {water}."


def _reply(text: str, calls: list[dict], results: list[dict]) -> str:
    names = [c["tool"] for c in calls]
    parts = []
    for c, r in zip(calls, results, strict=True):
        name = c["tool"]
        if name == "log_water":
            parts.append(_water_reply(r))
        elif name == "lookup_nutrition" and "log_meal" not in names:
            plate = _range(r["plate_kcal_low"], r["plate_kcal_high"])
            rough = "a rough estimate of " if r.get("confidence") == "low" else ""
            if _WANTS_LOG.search(text):
                parts.append(f"That's {rough}{plate}. {WHICH_MEAL}")
            else:
                parts.append(f"That's {rough}{plate}, {OFFER}")
        elif name == "log_meal":
            label = c["args"]["label"]
            if "lookup_nutrition" in names:
                plate = results[names.index("lookup_nutrition")]
                done = "it's already in your log" if r.get("duplicate") else f"I've logged it as your {label}"
                parts.append(
                    f"That's {_range(plate['plate_kcal_low'], plate['plate_kcal_high'])}, and {done}."
                )
            elif r.get("duplicate"):
                parts.append("That's already in your log.")
            else:
                parts.append(f"Logged your {label}: {_range(r['kcal_low'], r['kcal_high'])}.")
        elif name == "remember":
            if c["args"]["kind"] == "allergy" and "update_profile" in names:
                what = calls[names.index("update_profile")]["args"]["allergies"]
                parts.append(f"Got it, I'll remember you're allergic to {what}.")
            else:
                parts.append("Got it, I'll remember that.")
        elif name == "get_today_summary":
            parts.append(_summary_reply(r))
        elif name == "forget":
            parts.append("Done, I've forgotten that.")
        elif name == "update_meal":
            parts.append(f"Updated: that meal is now {_range(r['kcal_low'], r['kcal_high'])}.")
        elif name == "update_profile" and "water_goal_ml" in c["args"]:
            parts.append(f"Done, your water goal is now {r['profile']['water_goal_ml']} ml a day.")
    return " ".join(parts)


def plan(messages: list[dict], hour: int | None = None) -> dict:
    """The next step: a tool call, or the reply once this message's tool calls are done. `hour`
    is the user's local hour (0-23), when known."""
    at = _last_user(messages)
    if at is None:
        return {"text": HELP}
    text = _norm(messages[at]["text"])
    calls, reply = _intent(text, messages[:at], hour)
    if reply is not None:
        return {"text": reply}
    done = [m for m in messages[at + 1 :] if m["role"] == "tool_result"]
    for c, m in zip(calls, done, strict=False):
        if _failed(m["result"]):
            error = m["result"].get("error") if isinstance(m["result"], dict) else None
            detail = error or json.dumps(m["result"], default=str)
            if error and "Tell the user" in error:  # tools.guarded's crash error, addressed to the model
                detail = "it didn't work this time. Please try again in a moment."
            elif isinstance(m["result"], dict) and m["result"].get("budget"):  # the run budget refused it
                detail = "I've reached the limit of tool calls for this message. Please ask again."
            return {"text": f"Sorry, I couldn't {_COULD_NOT.get(c['tool'], 'do that')}: {detail}"}
    if len(done) < len(calls):
        return calls[len(done)]
    return {"text": _reply(text, calls, [m["result"] for m in done[: len(calls)]])}
