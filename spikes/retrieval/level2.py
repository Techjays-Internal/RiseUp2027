"""Level 2 of the utility search: the model reads the trigger once. A spike.

    cd backend
    uv run --with numpy python ../spikes/retrieval/level2.py
    uv run --with numpy python ../spikes/retrieval/level2.py \\
        --cases ../evals/search_hard.jsonl

Level 1 guesses what a trigger needs by arithmetic. Here one model call
says it: how likely each need matters, and a text that stands for "what
must be known". That text is turned into a vector, and every message is
measured against it instead of against the trigger's own words.

Two ways to ask for the text, each run twice:

- `ahead`: list the next steps to handle the trigger, and what each
  depends on from earlier mail;
- `mail`: write the earlier message that, if it exists, would matter most.

The ranking itself stays arithmetic (`utility_search.rank`). The model's
answers are kept in `runs/retrieval_lab/level2/`, so a rerun asks no
model. Delete that folder to ask again.
"""

import argparse
import asyncio
import hashlib
import json
import pathlib
import sys
import time
from typing import Any

import numpy
import pydantic
import pydantic_ai

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import bench as benches  # noqa: E402
import utility_search  # noqa: E402

from utility_driven_rag_agent.gathering.application import (  # noqa: E402
    gathering_service,
)
from utility_driven_rag_agent.gathering.domain import grading  # noqa: E402
from utility_driven_rag_agent.gathering.domain import needs  # noqa: E402
from utility_driven_rag_agent.gathering.infrastructure import (  # noqa: E402
    agents,
)
from utility_driven_rag_agent.gathering.infrastructure import (  # noqa: E402
    case_files,
)

ANSWERS = benches.LAB / "level2"
OUTPUT_TOKENS = 500
RUNS = (1, 2)

# The first two paragraphs are the app's own reading prompt
# (`utility_adapters.READ_SYSTEM`), so the needs are asked for alike.
_NEEDS = """\
You read one new message, the trigger, for the owner of a mailbox \
({owner}). You do not answer it and you do not search. You say what from \
the owner's EARLIER mail must be known to handle it.

Rate each need as none, low, medium or high:
- commitments: earlier promises or agreements, by the owner or to them, \
that handling the trigger must not break.
- requests: earlier open requests or deadlines the trigger touches.
- state: earlier figures, dates, terms or decisions about the same deal, \
contract or account, which the trigger may repeat, change or contradict.
- tone: the history with this person, where it changes a reply.
- background: general background, useful only if nothing else is known."""

SYSTEM = {
    "ahead": _NEEDS
    + """

Then think ahead. List the next steps the owner must take to handle the \
trigger. For each step, say what the owner must already know from earlier \
mail to take it: who asked for or promised what, which rule or term \
applies, which figure or date was agreed. Be concrete: use the people, \
companies, contract numbers and amounts of the trigger.""",
    "mail": _NEEDS
    + """

Then write the one earlier message that, if it is in the mailbox, would \
matter most for handling the trigger: the message the owner would regret \
not having read. Write it as that message would have been written, by the \
person who would have written it, weeks or months before the trigger. It \
may be about a rule, a promise or a request the trigger does not \
mention.""",
}


class _Levels(pydantic.BaseModel, frozen=True):
    commitments: needs.Level
    requests: needs.Level
    state: needs.Level
    tone: needs.Level
    background: needs.Level


class Ahead(_Levels, frozen=True):
    """The model's answer in the `ahead` style."""

    steps: list[str] = pydantic.Field(
        description=(
            "Up to five next steps. Each one sentence: the step, and what "
            "must be known from earlier mail to take it."
        )
    )


class Mail(_Levels, frozen=True):
    """The model's answer in the `mail` style."""

    subject: str = pydantic.Field(description="The earlier message's subject.")
    body: str = pydantic.Field(
        description="The earlier message's text, three to six sentences."
    )


OUTPUT: dict[str, type[_Levels]] = {"ahead": Ahead, "mail": Mail}


def _text(style: str, answer: dict[str, Any]) -> str:
    if style == "ahead":
        return " ".join(answer["steps"])
    return f"{answer['subject']}\n{answer['body']}"


async def ask(
    bench: benches.Bench, case: grading.Case, style: str, run: int
) -> dict[str, Any]:
    """The model's answer for one trigger. Asked once, then read from disk."""
    path = ANSWERS / f"{case.case_id}-{style}-{run}.json"
    if path.is_file():
        return json.loads(path.read_text("utf-8"))
    config = bench.config
    model, _, name = agents.build_models(
        config.llm_model, config.ollama_base_url
    )
    agent = pydantic_ai.Agent(
        model,
        output_type=pydantic_ai.NativeOutput(OUTPUT[style]),
        system_prompt=SYSTEM[style].format(owner=config.mailbox_owner),
        # The app's settings. The seed differs per run, so that two runs
        # are two draws and not one answer read twice.
        model_settings={
            "temperature": 0,
            "seed": run - 1,
            "max_tokens": OUTPUT_TOKENS,
            "thinking": False,
        },
        retries=2,
    )
    request = gathering_service.RunRequest(
        trigger=case.trigger_id,
        trigger_message=bench.trigger(case),
        # No goal: a model wrote the goals knowing the answers.
        goal=None,
        as_of=case.as_of,
        max_steps=1,
        time_limit_seconds=60.0,
    )
    started = time.perf_counter()
    result = await agent.run(agents.trigger_text(request))
    answer = {
        "case_id": case.case_id,
        "style": style,
        "run": run,
        "model": name,
        "seconds": round(time.perf_counter() - started, 2),
        "input_tokens": result.usage.input_tokens,
        "output_tokens": result.usage.output_tokens,
        **result.output.model_dump(mode="json"),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(answer, indent=2), "utf-8")
    return answer


async def embed_document(bench: benches.Bench, text: str) -> list[float]:
    """A text's vector as a stored message would get it. Kept on disk."""
    key = hashlib.sha256(
        f"document\n{bench.config.embed_model}\n{text}".encode()
    ).hexdigest()[:24]
    path = benches.LAB / "query_vectors" / f"{key}.json"
    if path.is_file():
        return json.loads(path.read_text("utf-8"))
    vector = (await bench._embedder.embed_documents([text]))[0]  # noqa: SLF001
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(vector), "utf-8")
    return vector


def level_2(
    store: utility_search.Store,
    numbers: utility_search.Numbers,
    style: str,
    run: int,
) -> benches.Route:
    """Level 2: the model's reading replaces the arithmetic guess."""

    async def route(bench: benches.Bench, case: grading.Case) -> list[str]:
        answer = await ask(bench, case, style, run)
        text = _text(style, answer)
        # A made-up message sits where stored messages sit. The steps are
        # a question about them.
        if style == "mail":
            vector = await embed_document(bench, text)
        else:
            vector = await bench.embed(text)
        matters = numpy.asarray(
            [
                utility_search.CONFIG.level_likelihood[
                    needs.Level(answer[kind.value])
                ]
                for kind in utility_search.KINDS
            ],
            dtype=numpy.float32,
        )
        query = utility_search.Query(
            matters=matters,
            need_vector=utility_search._unit(vector),  # noqa: SLF001
        )
        return utility_search.rank(store, case, query, numbers)[0]

    return route


async def main() -> None:
    """Runs levels 0, 1 and 2 on a case file."""
    parser = argparse.ArgumentParser(description="Utility search, level 2.")
    parser.add_argument("--cases", type=pathlib.Path, default=benches.GOLDEN)
    arguments = parser.parse_args()
    bench = benches.Bench()
    store = await utility_search.build_store(bench)
    cases = [
        case
        for case in case_files.load_cases(arguments.cases.resolve())
        if benches.groups(case)
    ]
    print(f"cases   {len(cases)} from {arguments.cases.resolve()}")
    numbers = utility_search.Numbers()
    # Ask the model first, so that no route's time includes the call.
    seconds: list[float] = []
    for style in SYSTEM:
        for run in RUNS:
            for case in cases:
                answer = await ask(bench, case, style, run)
                seconds.append(answer["seconds"])
                text = _text(style, answer)
                if style == "mail":
                    await embed_document(bench, text)
                else:
                    await bench.embed(text)
    print(
        f"model   1 call per trigger, {sum(seconds) / len(seconds):.1f} s "
        "on average (not in the ms column)\n"
    )
    routes: dict[str, benches.Route] = {
        **benches.BASELINES,
        "level 1": utility_search.level_1(store, numbers),
    }
    for style in SYSTEM:
        for run in RUNS:
            routes[f"level 2 {style} #{run}"] = level_2(
                store, numbers, style, run
            )
    await utility_search.report(bench, routes, cases)


if __name__ == "__main__":
    asyncio.run(main())
