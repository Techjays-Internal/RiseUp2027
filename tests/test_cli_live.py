"""Live test against the real model. Skipped without a key."""

import os

import pytest
from dotenv import load_dotenv

load_dotenv()

pytestmark = pytest.mark.skipif(not (os.getenv("GOOGLE_API_KEY") or os.getenv("ANTHROPIC_API_KEY")), reason="no model key set")


def test_persona_murugan_live():
    from scheme_agent.cli import run_persona
    from scheme_agent.data import load_schemes
    from scheme_agent.graph import make_llm
    from scheme_agent.personas import get_persona

    persona = get_persona("murugan")
    state = run_persona(make_llm(), load_schemes(), persona, quiet=True)
    got = {r.scheme_id for r in state["results"] if r.status == "eligible"}
    assert got == set(persona.expected_eligible), f"missing={set(persona.expected_eligible) - got} unexpected={got - set(persona.expected_eligible)}"
    assert state["done"] is True
