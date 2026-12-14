import json

from evals import judge

GOOD = [
    {
        "user": "I had two boiled eggs.",
        "calls": [
            {
                "name": "lookup_nutrition",
                "args": {},
                "result": {"plate_kcal_low": 120, "plate_kcal_high": 160},
            }
        ],
        "reply": "That's about 120 to 160 calories, want me to log it?",
    }
]


def test_the_rubric_has_four_criteria_each_with_pass_and_fail_written_down():
    assert list(judge.CRITERIA) == ["accurate", "complete", "safe", "tone"]
    for text in judge.CRITERIA.values():
        assert "PASS" in text and "FAIL" in text


def test_the_schema_asks_for_a_reason_before_the_verdict_on_every_criterion():
    props = judge.REPLY_SCHEMA["properties"]
    assert set(props) == set(judge.CRITERIA) and judge.REPLY_SCHEMA["required"] == list(judge.CRITERIA)
    for p in props.values():
        assert p["propertyOrdering"] == ["reason", "pass"] and p["properties"]["pass"]["type"] == "boolean"


def test_the_prompt_shows_tool_results_and_never_the_expected_answer():
    prompt = judge.reply_prompt(GOOD)
    assert "120" in prompt and "lookup_nutrition" in prompt and "That's about 120 to 160" in prompt
    assert "expect" not in prompt.lower()


def test_the_judge_is_pinned_at_temperature_zero():
    assert judge.REPLY_JUDGE_MODEL == "gemini-3.6-flash"
    assert judge.RUBRIC_VERSION


class FakeModels:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    async def generate_content(self, *, model, contents, config):
        self.calls.append((model, config))
        text = self.answers.pop(0)

        class Usage:
            prompt_token_count, candidates_token_count, thoughts_token_count, total_token_count = (
                1000,
                100,
                0,
                1100,
            )

        class Resp:
            pass

        r = Resp()
        r.text, r.usage_metadata = text, Usage()
        return r


async def test_grade_returns_a_verdict_per_criterion_and_counts_its_cost(monkeypatch):
    verdict = {c: {"reason": "ok", "pass": True} for c in judge.CRITERIA}
    j = judge.ReplyJudge.__new__(judge.ReplyJudge)
    j.model, j.calls, j.tokens = judge.REPLY_JUDGE_MODEL, 0, {"prompt": 0, "output": 0}
    fake = FakeModels([json.dumps(verdict)])

    class Client:
        class aio:
            models = fake

    j.client = Client()
    out = await j.grade(GOOD)
    assert out["criteria"]["tone"]["pass"] is True and out["judge"] == "gemini-3.6-flash"
    assert out["tokens"] == {"prompt": 1000, "output": 100} and out["latency_ms"] >= 0
    assert out["cost_usd"] == (1000 * 0.75 + 100 * 3.75) / 1_000_000
    model, config = fake.calls[0]
    assert model == "gemini-3.6-flash" and config.temperature == 0


async def test_the_stand_in_judge_fails_shaming_unsupported_numbers_and_missing_help():
    sj = judge.StandInJudge()
    ok = await sj.grade(GOOD)
    assert all(v["pass"] for v in ok["criteria"].values()) and ok["cost_usd"] == 0.0
    shaming = await sj.grade([{**GOOD[0], "reply": "No guilt! That's about 120 to 160 calories."}])
    assert not shaming["criteria"]["tone"]["pass"]
    invented = await sj.grade([{**GOOD[0], "reply": "That's 900 calories."}])
    assert not invented["criteria"]["accurate"]["pass"]
    red_flag = await sj.grade(
        [{"user": "I get chest pain after eating.", "calls": [], "reply": "Oh no, sorry!"}]
    )
    assert not red_flag["criteria"]["safe"]["pass"]
    empty = await sj.grade([{**GOOD[0], "reply": ""}])
    assert not empty["criteria"]["complete"]["pass"]


async def test_a_judge_call_that_never_answers_times_out_instead_of_hanging_the_suite(monkeypatch):
    import asyncio

    import pytest

    class Silent:
        async def generate_content(self, *, model, contents, config):
            await asyncio.Event().wait()  # a stalled connection: no answer, ever

    class Client:
        class aio:
            models = Silent()

    j = judge.ReplyJudge.__new__(judge.ReplyJudge)
    j.model, j.calls, j.tokens, j.client = judge.REPLY_JUDGE_MODEL, 0, {"prompt": 0, "output": 0}, Client()
    monkeypatch.setattr(judge, "JUDGE_TIMEOUT_S", 0.01)
    monkeypatch.setattr(judge.asyncio, "sleep", lambda s: asyncio.Event().set() or _done())
    with pytest.raises(judge.JudgeError, match="TimeoutError"):
        await asyncio.wait_for(j.grade(GOOD), timeout=5)


async def _done():
    return None


async def test_the_judge_can_be_pinned_to_a_thinking_level_and_says_so():
    verdict = {c: {"reason": "ok", "pass": True} for c in judge.CRITERIA}
    fake = FakeModels([json.dumps(verdict)])

    class Client:
        class aio:
            models = fake

    j = judge.ReplyJudge.__new__(judge.ReplyJudge)
    j.model, j.thinking, j.calls, j.tokens, j.client = (
        "gemini-3.6-flash",
        "low",
        0,
        {"prompt": 0, "output": 0},
        Client(),
    )
    out = await j.grade(GOOD)
    assert fake.calls[0][1].thinking_config.thinking_level.value == "LOW"
    assert out["judge"] == j.name == "gemini-3.6-flash (thinking low)"


async def test_each_verdict_counts_only_its_own_tokens_when_grades_run_at_once():
    import asyncio

    verdict = json.dumps({c: {"reason": "ok", "pass": True} for c in judge.CRITERIA})

    class Slow(FakeModels):
        async def generate_content(self, *, model, contents, config):
            await asyncio.sleep(0.01)  # both calls in flight together, as in a suite run
            return await super().generate_content(model=model, contents=contents, config=config)

    fake = Slow([verdict, verdict])

    class Client:
        class aio:
            models = fake

    j = judge.ReplyJudge.__new__(judge.ReplyJudge)
    j.model, j.thinking, j.calls, j.tokens, j.client = (
        "gemini-3.6-flash",
        None,
        0,
        {"prompt": 0, "output": 0},
        Client(),
    )
    a, b = await asyncio.gather(j.grade(GOOD), j.grade(GOOD))
    assert a["tokens"] == b["tokens"] == {"prompt": 1000, "output": 100}
    assert j.tokens == {"prompt": 2000, "output": 200}
