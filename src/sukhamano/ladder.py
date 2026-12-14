"""The escalation ladder: pure rules, no LLM, so every decision is explainable and testable.

Order matters. The first rule that matches wins:
  urgent        a red-flag symptom (chest pain, fall, breathing, stroke signs, can't keep fluids down, bleeding,
                a crisis-level BP reading) -> alert family now
  alert_family  an extra dose taken by mistake (the same day, D-117)
  suggest_doctor a symptom the family was already alerted about is still there
  alert_family  the same symptom on 2+ days this week, or doses missed on 2+ days
  follow_up     a missed dose, no reply, or a new symptom today
  all_good      nothing to act on
"""

from datetime import date
from typing import Literal, TypedDict

Decision = Literal["urgent", "suggest_doctor", "alert_family", "follow_up", "all_good"]

RED_FLAGS = {"chest_pain", "breathing", "fall", "stroke_signs", "cant_keep_fluids", "bleeding", "high_bp"}
WINDOW_DAYS = 7


class DayRecord(TypedDict):
    day: int
    dose: Literal["taken", "missed", "unknown"]
    symptoms: list[str]


WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def day_label(day: int) -> str:
    """Simulated days are 1-7 (Mon-Sun); live days are date ordinals."""
    if day <= 7:
        return WEEKDAYS[day - 1]
    return date.fromordinal(day).strftime("%a %d %b")


def _days(days: list[int]) -> str:
    labels = [day_label(d) for d in days]
    return labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + " and " + labels[-1]


def _window(history: list[DayRecord], today: int) -> list[DayRecord]:
    return [d for d in history if today - WINDOW_DAYS < d["day"] <= today]


def symptom_days(history: list[DayRecord], today: int, symptom: str) -> list[int]:
    return [d["day"] for d in _window(history, today) if symptom in d["symptoms"]]


def missed_days(history: list[DayRecord], today: int) -> list[int]:
    return [d["day"] for d in _window(history, today) if d["dose"] == "missed"]


def decide(
    history: list[DayRecord],
    today: int,
    silent: bool,
    alerted: list[str],
    doctor_suggested: bool,
) -> tuple[Decision, str]:
    """Decide what to do after today's latest event. Returns (decision, reason in plain words)."""
    record = next((d for d in history if d["day"] == today), None)
    today_symptoms = record["symptoms"] if record else []
    today_missed = bool(record) and record["dose"] == "missed"

    red = sorted(set(today_symptoms) & RED_FLAGS)
    if red:
        return "urgent", f"Red-flag symptom reported: {', '.join(red)}"

    if "extra_dose" in today_symptoms:
        return "alert_family", "Took an extra dose today (more than the usual dose)"

    persisting = [s for s in today_symptoms if s in alerted]
    if persisting and not doctor_suggested:
        return "suggest_doctor", f"{persisting[0]} is still there after the family was alerted"

    for s in today_symptoms:
        days = symptom_days(history, today, s)
        if len(days) >= 2:
            reason = f"{s} on {len(days)} days this week ({_days(days)})"
            if today_missed:
                reason += "; medicine missed today"
            return "alert_family", reason

    missed = missed_days(history, today)
    if today_missed and len(missed) >= 2:
        return "alert_family", f"Medicine missed on {len(missed)} days this week ({_days(missed)})"

    if silent:
        return "follow_up", "No reply to today's check-in"
    if today_missed:
        return "follow_up", "Medicine not taken yet today"
    if today_symptoms:
        return "follow_up", f"New symptom today: {', '.join(today_symptoms)}"
    if record and record["dose"] == "taken":
        return "all_good", "Medicine taken, no symptoms"
    return "all_good", "Nothing to act on"
