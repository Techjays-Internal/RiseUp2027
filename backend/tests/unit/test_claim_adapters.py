"""The compiler's model calls. No network: fake models only."""

import json

import pydantic_ai
from pydantic_ai import messages as pai_messages
from pydantic_ai.models import function as function_models

from utility_driven_rag_agent.gathering.application import extraction
from utility_driven_rag_agent.gathering.infrastructure import claim_adapters

_PROFILE = pydantic_ai.ModelProfile(supports_json_schema_output=True)

_GOOD = {
    "claims": [
        {
            "kind": "decision",
            "text": "Ed will not supply MCV 2.",
            "quote": "We will NOT supply MCV 2.",
            "label": "observed",
            "people": ["Ed"],
            "organizations": [],
            "projects": ["MCV 2"],
            "contract_ids": [],
            "valid_from": "",
            "valid_to": "",
            "change": "none",
        }
    ],
    "aliases": [],
}


def _model(*answers: str) -> function_models.FunctionModel:
    """A model that gives the answers in turn, then repeats the last."""
    left = list(answers)

    def answer(
        messages: list[pai_messages.ModelMessage],
        info: function_models.AgentInfo,
    ) -> pai_messages.ModelResponse:
        text = left.pop(0) if len(left) > 1 else left[0]
        return pai_messages.ModelResponse(parts=[pai_messages.TextPart(text)])

    return function_models.FunctionModel(answer, profile=_PROFILE)


async def test_a_well_formed_answer_becomes_a_proposal():
    extractor = claim_adapters.PydanticAIExtractor(_model(json.dumps(_GOOD)))

    found = await extractor.extract("system", "EMAIL m-1", output_tokens=1500)

    assert found.extraction is not None
    assert found.extraction.claims[0].quote == "We will NOT supply MCV 2."
    assert found.call.name == extraction.EXTRACTOR
    assert found.call.requests == 1
    assert found.call.error == ""
    assert found.call.input_tokens > 0


async def test_one_malformed_answer_is_retried_and_both_attempts_count():
    extractor = claim_adapters.PydanticAIExtractor(
        _model('{"claims": "not a list"}', json.dumps(_GOOD))
    )

    found = await extractor.extract("system", "EMAIL m-1", output_tokens=1500)

    assert found.extraction is not None
    assert found.call.requests == 2


async def test_answers_that_stay_malformed_give_no_proposal_and_an_error():
    extractor = claim_adapters.PydanticAIExtractor(_model("this is not json"))

    found = await extractor.extract("system", "EMAIL m-1", output_tokens=1500)

    assert found.extraction is None
    assert found.call.error
    assert found.call.requests == 3
    assert found.call.output_tokens > 0


async def test_an_unknown_kind_or_label_is_malformed():
    wrong = json.loads(json.dumps(_GOOD))
    wrong["claims"][0]["kind"] = "rumour"
    extractor = claim_adapters.PydanticAIExtractor(_model(json.dumps(wrong)))

    found = await extractor.extract("system", "EMAIL m-1", output_tokens=1500)

    assert found.extraction is None


async def test_the_linker_answers_with_numbers():
    linker = claim_adapters.PydanticAILinker(
        _model('{"replaces": [1], "withdraws": []}')
    )

    found = await linker.link("system", "NEW fact")

    assert found.links == extraction.RawLinks(replaces=[1], withdraws=[])
    assert found.call.name == extraction.LINKER


async def test_a_linker_that_stays_malformed_gives_no_links():
    linker = claim_adapters.PydanticAILinker(_model("nonsense"))

    found = await linker.link("system", "NEW fact")

    assert found.links is None
    assert found.call.error


async def test_the_fake_models_answer_with_nothing_found():
    extract_model, link_model, name = claim_adapters.build_models(
        "test", "http://localhost:11434/v1"
    )

    found = await claim_adapters.PydanticAIExtractor(extract_model).extract(
        "system", "EMAIL m-1", output_tokens=1500
    )
    links = await claim_adapters.PydanticAILinker(link_model).link(
        "system", "NEW fact"
    )

    assert "FAKE" in name
    assert found.extraction == extraction.RawExtraction(claims=[], aliases=[])
    assert links.links == extraction.RawLinks(replaces=[], withdraws=[])


async def test_an_answer_cut_at_its_length_is_marked_cut_off():
    def cut(
        messages: list[pai_messages.ModelMessage],
        info: function_models.AgentInfo,
    ) -> pai_messages.ModelResponse:
        assert info.model_settings is not None
        assert info.model_settings.get("max_tokens") == 700
        return pai_messages.ModelResponse(
            parts=[pai_messages.TextPart(json.dumps(_GOOD)[:120])],
            finish_reason="length",
        )

    extractor = claim_adapters.PydanticAIExtractor(
        function_models.FunctionModel(cut, profile=_PROFILE)
    )

    found = await extractor.extract("system", "EMAIL m-1", output_tokens=700)

    assert found.extraction is None
    assert found.call.cut_off
    assert "OutputTokenLimitExceeded" in found.call.error
    assert found.call.requests == 1


async def test_a_malformed_answer_is_not_marked_cut_off():
    extractor = claim_adapters.PydanticAIExtractor(_model("nonsense"))

    found = await extractor.extract("system", "EMAIL m-1", output_tokens=1500)

    assert found.extraction is None
    assert not found.call.cut_off
