"""Turn an elder's reply into structured facts.

Button taps are mapped directly (instant, no LLM). Free text goes to Claude with a
fixed symptom vocabulary (via SubAPI, see decision D-025), so "unsteady" and "dizzy" land on the same symptom and the
ladder can connect them across days. The model is used when SubAPI is configured or SUKHAMANO_READER=llm (then any backend in llm.py,
including the claude command). If it is not configured or fails, a keyword fallback is used.
"""

import logging
import os
import re
from typing import Literal

from pydantic import BaseModel

log = logging.getLogger("sukhamano.extract")

SYMPTOMS = [
    "dizziness", "headache", "fever", "nausea", "weakness", "pain",
    "chest_pain", "breathing", "fall", "low_mood", "general_unwell", "stroke_signs",
]

BUTTONS = {
    "taken": {"dose": "taken", "symptoms": [], "unwell": False},
    "not_yet": {"dose": "missed", "symptoms": [], "unwell": False},
    "unwell": {"dose": "unknown", "symptoms": [], "unwell": True},
}

# Each entry is a regular expression matched at a word start. Red flags (chest_pain, breathing,
# fall) match real phrases only, so "fall asleep" or a congested chest is not an emergency (D-053).
KEYWORDS = {
    "dizziness": ["dizzy", "dizziness", "unsteady", "giddy", "chakkar", "lightheaded", "sar ghoom", "ghoom raha"],
    "headache": ["headache", "head pain", "sir dard"],
    "fever": ["fever", "bukhar", "temperature"],
    "nausea": ["nausea", "vomit", "ulti"],
    "weakness": ["weak", "tired", "kamzori", "thakaan", "thaka", "thaki", "exhausted"],
    "chest_pain": [r"chest\W+(?:\w+\W+){0,2}(?:pain|hurt|tight|ache|pressure|heav)",
                   r"(?:pain|tight\w*|pressure|heaviness)\W+in\W+(?:my\W+)?chest", "seene"],
    "breathing": ["breathless", r"short(?:ness)? of breath",
                  r"(?:can'?t|cannot|trouble|difficulty|hard to|struggling to)\W+breath", "saans"],
    "fall": ["fell", "fallen", r"fall(?:ing)? down", "had a fall", "slipped", "gir gay", "gir pad"],
    "low_mood": ["sad", "lonely", "udaas"],
    # Stroke warning signs (face, arm, speech) are a red flag like chest pain (D-056).
    "stroke_signs": [r"face\W+(?:\w+\W+){0,3}droop", "droop", "slurr",
                     r"(?:arm|leg)\W+(?:\w+\W+){0,2}(?:heavy|numb|dead|weak)",
                     r"(?:can'?t|cannot) (?:lift|move) (?:my )?(?:arm|leg)", r"(?:can'?t|cannot) speak",
                     r"muh\W+(?:\w+\W+)?tedha", "zubaan", r"haath\W+(?:\w+\W+)?sunn"],
    "pain": ["pain", "hurt", "ache", "dard", "sore"],  # D-050
    "general_unwell": ["not feeling", "not well", "unwell", "tabiyat", "bimar", "didn't sleep",
                       "didnt sleep", "no sleep", "not good", r"(?:couldn'?t|can'?t|cannot) (?:fall )?a?sleep",
                       "fall asleep", "neend nahi", "cold", "cough", "congest", "khansi", "zukam"],
}

# Words that say "I'm fine" (D-050). A typed reply with no medicine status, no symptom and none of
# these is "unclear": the agent asks for more instead of assuming all is well.
POSITIVE = ["fine", "good", "great", "well", "better", "theek", "thik", "accha", "achha", "ok",
            "okay", "sukham", "all good", "badhiya"]


class Extraction(BaseModel):
    dose: Literal["taken", "missed", "unknown"]
    symptoms: list[Literal[
        "dizziness", "headache", "fever", "nausea", "weakness", "pain",
        "chest_pain", "breathing", "fall", "low_mood", "general_unwell", "stroke_signs",
    ]]


PROMPT = """You read one WhatsApp reply from an elderly person to a daily medicine check-in.
Return:
- dose: "taken" if they say they took today's medicine, "missed" if they say they skipped or
  have not taken it, otherwise "unknown".
- symptoms: every symptom they mention, mapped to the closest item in this list only:
  {symptoms}. Map synonyms (unsteady, giddy -> dizziness; any ache or hurt -> pain; "not feeling
  well", poor sleep, a cold, cough or congestion -> general_unwell). Empty list if none.
  stroke_signs for a drooping face, a weak, heavy or numb arm or leg, or slurred or lost speech.
  Red flags are strict: chest_pain only for pain, tightness or pressure in the chest; breathing
  only for real trouble breathing (short of breath, can't breathe); fall only for an actual fall
  ("couldn't fall asleep" is not a fall). Leave out symptoms the person says they do not have.
The reply may be in English, Hindi or Hinglish. Do not give medical advice.

Reply: {text}"""


MEDICINE = r"(?:medicine|medicines|tablet|tablets|pill|pills|dose|meds|goli|dawai|bp)"
MISSED = [r"\b(?:skip|skipped|missed|forgot|forget)\b",
          r"\b(?:haven'?t|have not|hasn'?t|didn'?t|did not|not|never|yet to)\s+(?:\w+\s+){0,2}(?:take|taken|took|had|have)\b",
          r"\bnahi?n? (?:li|liya|khayi|khaai)\b", r"^\s*not yet\b"]
TAKEN = [r"\btaken\b", rf"\btook\s+(?:\w+\s+){{0,2}}{MEDICINE}", r"\btook (?:it|them)\b",
         rf"\bhad\s+(?:my\s+)?{MEDICINE}", r"\b(?:le|kha) li\b", r"\bdone\b"]

NEGATIONS_BEFORE = {"no", "not", "never", "without", "nor", "didn't", "didnt", "don't", "dont", "isn't", "isnt"}
NEGATIONS_AFTER = {"nahi", "nahin", "nai"}
RED_FLAG_SYMPTOMS = {"chest_pain", "breathing", "fall", "stroke_signs"}  # same as ladder.RED_FLAGS


def _negated(clause: str, start: int, end: int) -> bool:
    """'no dizziness', 'not dizzy', 'chakkar nahi aa raha': a negation word close to the match (D-053)."""
    before = clause[:start].split()[-3:]
    after = clause[end:].split()[:4]
    return any(w in NEGATIONS_BEFORE for w in before) or any(w in NEGATIONS_AFTER for w in after)


def keyword_extract(text: str) -> dict:
    t = text.lower().replace("\u2019", "'")
    clauses = re.split(r"[,.;!?]|\bbut\b|\blekin\b|\band\b|\baur\b", t)
    symptoms = []
    for symptom, patterns in KEYWORDS.items():
        for clause in clauses:
            for pattern in patterns:
                for m in re.finditer(rf"\b{pattern}", clause):
                    # Red flags are never negated away: "no chest pain" still alerts (the safe side).
                    if symptom in RED_FLAG_SYMPTOMS or not _negated(clause, m.start(), m.end()):
                        symptoms.append(symptom)
    symptoms = list(dict.fromkeys(symptoms))
    # Medicine status (D-056): a negated "take" is a miss, and "took" counts only with a medicine word,
    # so "I haven't taken my medicine yet" is missed and "took a walk" says nothing about medicine.
    if any(re.search(p, t) for p in MISSED):
        dose = "missed"
    elif any(re.search(p, t) for p in TAKEN):
        dose = "taken"
    else:
        dose = "unknown"
    return {"dose": dose, "symptoms": symptoms, "unwell": bool(symptoms)}


def llm_extract(text: str) -> dict:
    """Ask the model (through SubAPI) for the dose status and symptoms, as validated JSON."""
    from . import llm

    message = llm.chat(
        [{"role": "user", "content": PROMPT.format(symptoms=", ".join(SYMPTOMS), text=text)}],
        response_format={"type": "json_schema", "json_schema": {
            "name": "extraction", "schema": Extraction.model_json_schema()}},
        purpose="extract_symptoms",
    )
    out = Extraction.model_validate_json(message["content"])
    return {"dose": out.dose, "symptoms": list(out.symptoms), "unwell": bool(out.symptoms)}


def extract(kind: str, text: str) -> dict:
    if kind == "button":
        return dict(BUTTONS.get(text, {"dose": "unknown", "symptoms": [], "unwell": False}))
    if kind == "silence":
        return {"dose": "unknown", "symptoms": [], "unwell": False}
    facts = None
    if os.getenv("LLM_BASE_URL") or os.getenv("SUKHAMANO_READER") == "llm":  # D-048
        try:
            facts = llm_extract(text)
        except Exception as e:  # one line, not a traceback: this shows on the demo screen (D-038)
            log.warning("LLM unavailable (%s); using keywords", type(e).__name__)
    if facts is None:
        facts = keyword_extract(text)
    facts["unclear"] = facts["dose"] == "unknown" and not facts["symptoms"] and not is_positive(text)
    return facts


def is_positive(text: str) -> bool:
    """True if the reply says the person is fine ("all good", "sab theek hai")."""
    t = text.lower()
    if re.search(r"\bnot (feeling )?(good|great|well|fine|ok)", t):
        return False
    return any(re.search(rf"\b{w}\b", t) for w in POSITIVE)
