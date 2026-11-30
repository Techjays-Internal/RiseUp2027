"""Invented demo citizens. No real people, no real data."""

import json
from pathlib import Path

from pydantic import BaseModel, Field

from .data import DATA_DIR
from .rules import match_all
from .state import Profile, Scheme

PERSONAS_PATH = DATA_DIR / "personas.json"


class Persona(BaseModel):
    name: str
    story: str
    profile: Profile
    expected_eligible: list[str] = Field(default_factory=list)


def load_personas(path: Path | None = None) -> list[Persona]:
    raw = json.loads((path or PERSONAS_PATH).read_text(encoding="utf-8"))
    return [Persona.model_validate(item) for item in raw]


def get_persona(name: str, personas: list[Persona] | None = None) -> Persona:
    for p in personas or load_personas():
        if p.name.lower() == name.lower():
            return p
    raise KeyError(name)


def check_persona_offline(persona: Persona, schemes: list[Scheme]) -> tuple[set[str], set[str]]:
    """Run the matcher on the persona's full profile. Returns (missing, unexpected) eligible ids."""
    got = {r.scheme_id for r in match_all(schemes, persona.profile) if r.status == "eligible"}
    want = set(persona.expected_eligible)
    return want - got, got - want
