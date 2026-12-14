"""Level 3 of the utility search: the model reads each mail once. A spike.

    cd backend
    uv run python ../spikes/retrieval/level3.py            # 20 mails, timing
    uv run python ../spikes/retrieval/level3.py --all      # the whole mailbox

Levels 1 and 2 guess what a stored mail is good for from its words. Here
the model reads the mail when it is stored and says it: which of the five
needs a later trigger could have that this mail would serve, and one line
on what the mail establishes.

Without `--all` this only measures. It reads 20 mails (the critical mail
of every search-hard case, then mail picked by a fixed seed), prints what
the model said, and says how long the whole mailbox would take. Nothing
is ranked with 20 answers: a ranking where only the wanted mail was read
by the model would flatter it.

`--all` is the storage pass itself. It is long (see the estimate) and was
not run: it waits for the owner's go-ahead. Answers are kept in
`runs/retrieval_lab/level3/`, one file per mail, so a pass that stops can
go on where it stopped.
"""

import argparse
import asyncio
import json
import pathlib
import random
import sys
import time
from typing import Any

import pydantic
import pydantic_ai

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import bench as benches  # noqa: E402

from utility_driven_rag_agent.gathering.domain import mail  # noqa: E402
from utility_driven_rag_agent.gathering.domain import needs  # noqa: E402
from utility_driven_rag_agent.gathering.infrastructure import (  # noqa: E402
    agents,
)
from utility_driven_rag_agent.gathering.infrastructure import (  # noqa: E402
    case_files,
)

ANSWERS = benches.LAB / "level3"
HARD = benches.ROOT / "evals" / "search_hard.jsonl"
SAMPLE = 20
SEED = 7
OUTPUT_TOKENS = 200
# A longer mail is cut here, so the prompt stays far inside the context.
MAIL_CHARS = 6000

SYSTEM = """\
You file one message from the mailbox of {owner} for later use. You do \
not answer it. Weeks or months from now a new message will arrive that \
does not use the same words, and someone will have to act on it. Say what \
this message would be good for then.

Rate each use as none, low, medium or high:
- commitments: it holds a promise, an agreement, a decision or a standing \
instruction that later action must not break.
- requests: it holds an open request or a deadline.
- state: it holds figures, dates, terms or a status of a deal, contract \
or account that a later message may repeat, change or contradict.
- tone: it shows the history with a person, where that changes a reply.
- background: it is general background only.

Most mail is none on every line: chat, thanks, newsletters, logistics of \
one day. Rate what the message itself establishes, not its topic."""


class Filed(pydantic.BaseModel, frozen=True):
    """What the model says a stored message is good for."""

    commitments: needs.Level
    requests: needs.Level
    state: needs.Level
    tone: needs.Level
    background: needs.Level
    establishes: str = pydantic.Field(
        description=(
            "One sentence: what a later reader must take from this "
            "message. Empty if nothing."
        )
    )


def _text(message: mail.Message) -> str:
    people = ", ".join(message.to[:6])
    return (
        f"Date: {message.sent_at[:10]}\nFrom: {message.sender}\n"
        f"To: {people}\nSubject: {message.subject}\n\n"
        f"{message.body[:MAIL_CHARS]}"
    )


async def file_one(
    agent: Any, name: str, message: mail.Message
) -> dict[str, Any]:
    """The model's answer for one message. Asked once, then read from disk."""
    path = ANSWERS / f"{message.id}.json"
    if path.is_file():
        return json.loads(path.read_text("utf-8"))
    started = time.perf_counter()
    result = await agent.run(_text(message))
    answer = {
        "id": message.id,
        "model": name,
        "seconds": round(time.perf_counter() - started, 2),
        "input_tokens": result.usage.input_tokens,
        "output_tokens": result.usage.output_tokens,
        **result.output.model_dump(mode="json"),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(answer, indent=2), "utf-8")
    return answer


def _line(message: mail.Message, answer: dict[str, Any]) -> str:
    levels = " ".join(
        f"{kind.value[:4]}={answer[kind.value]}" for kind in needs.NeedKind
    )
    return (
        f"{message.id} {message.sent_at[:10]} | {message.subject[:38]:<38} | "
        f"{levels}\n      {answer['establishes'][:150]}"
    )


async def main() -> None:
    """Files a sample of the mailbox, or all of it, and reports the time."""
    parser = argparse.ArgumentParser(description="Utility search, level 3.")
    parser.add_argument("--all", action="store_true")
    arguments = parser.parse_args()
    bench = benches.Bench()
    config = bench.config
    model, _, name = agents.build_models(
        config.llm_model, config.ollama_base_url
    )
    agent = pydantic_ai.Agent(
        model,
        output_type=pydantic_ai.NativeOutput(Filed),
        system_prompt=SYSTEM.format(owner=config.mailbox_owner),
        model_settings={
            "temperature": 0,
            "seed": 0,
            "max_tokens": OUTPUT_TOKENS,
            "thinking": False,
        },
        retries=2,
    )
    messages = bench.mailbox.all_messages()
    by_id = {message.id: message for message in messages}
    wanted: list[mail.Message] = []
    if HARD.is_file():
        for case in case_files.load_cases(HARD):
            wanted += [by_id[i] for i in case.critical_ids]
    if arguments.all:
        chosen = messages
    else:
        rest = [m for m in messages if m not in wanted]
        chosen = wanted + random.Random(SEED).sample(rest, SAMPLE - len(wanted))

    seconds: list[float] = []
    for number, message in enumerate(chosen, 1):
        answer = await file_one(agent, name, message)
        seconds.append(answer["seconds"])
        if not arguments.all:
            mark = "wanted" if message in wanted else "sample"
            print(f"{mark}  {_line(message, answer)}")
        elif number % 200 == 0:
            print(f"  {number} of {len(chosen)}", flush=True)
    each = sum(seconds) / len(seconds)
    print(
        f"\nmodel   {name}, {each:.1f} s per mail on average over "
        f"{len(seconds)} mails"
    )
    print(
        f"whole mailbox: {len(messages)} mails, about "
        f"{each * len(messages) / 60:.0f} minutes"
    )


if __name__ == "__main__":
    asyncio.run(main())
