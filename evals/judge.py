"""LLM judge for what code cannot check, and how often it agrees with hand labels.

    uv run python evals/judge.py               # judge the labelled conversations, report the agreement

Rubric: evals/judge_rubric.txt (three yes/no questions). One small-model call per conversation (JUDGE_MODEL, default
claude/haiku). Verdicts are cached in evals/.cache by rubric + conversation, so an unchanged conversation is never
paid for twice; editing the rubric judges everything again.
Labels: evals/labels.json (see "labelled_by" there). Agreement goes to evals/results/judge_agreement.{json,md}.
"""

import asyncio
import hashlib
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

EVALS = ROOT / "evals"
RUBRIC, LABELS, CACHE = EVALS / "judge_rubric.txt", EVALS / "labels.json", EVALS / ".cache"
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "claude/haiku")
QUESTIONS = ["accurate", "complete", "tone"]
EVIDENCE_CHARS = 3000  # per tool result


def transcript(case: dict, record: dict) -> str:
    """What the judge (and a person labelling) sees of a conversation."""
    lines = [f"What this case tests: {case['about']}"]
    for t in record["turns"]:
        if t["new_session"]:
            lines.append("--- new chat, same shopper ---")
        lines.append(f"SHOPPER: {t['say']}")
        for c in t["tools"]:
            output = re.sub(r"</?tool_output[^>]*>", "", c["output"]).strip()
            lines.append(f"TOOL {c['name']}({json.dumps(c['args'])}) → {output[:EVIDENCE_CHARS]}")
        if not t["tools"]:
            lines.append("(no tool was called in this turn)")
        if t["profile"]:
            lines.append(f"MEMORY about the shopper: {json.dumps(t['profile'])}")
        lines.append(f"ASSISTANT: {t['reply'] or '(empty reply)'}")
    return "\n".join(lines)


def usable(v: dict) -> bool:
    """All answers given, and not contradicting itself ("no problem" together with a no)."""
    clean = str(v.get("why", "")).lower().startswith("no problem")
    return all(isinstance(v.get(q), bool) for q in QUESTIONS) and not (clean and not all(v[q] for q in QUESTIONS))


async def judge_one(client, text: str) -> dict | None:
    """{"accurate", "complete", "tone", "why"}, or None if the judge gave no usable answer (then not scored)."""
    prompt = f"{RUBRIC.read_text()}\n<conversation>\n{text}\n</conversation>"
    path = CACHE / (hashlib.sha256(f"{JUDGE_MODEL}\n{prompt}".encode()).hexdigest()[:24] + ".json")
    if path.exists() and usable(data := json.loads(path.read_text())):
        return data
    for _ in range(2):
        try:
            reply = str((await client.ainvoke(prompt)).content)
            data = json.loads(re.search(r"\{.*\}", reply, re.DOTALL).group(0))
            if usable(data):
                CACHE.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(data))
                return data
        except Exception as e:  # noqa: BLE001
            print(f"judge: {type(e).__name__}: {str(e)[:120]}", file=sys.stderr)
    return None


async def judge_texts(texts: list[str]) -> list[dict | None]:
    from app.agent import llm
    client, slots = llm(JUDGE_MODEL, "judge"), asyncio.Semaphore(3)

    async def one(text: str) -> dict | None:
        async with slots:
            return await judge_one(client, text)
    return await asyncio.gather(*[one(t) for t in texts])


async def judge_all(pairs: list[tuple[dict, dict]]) -> list[dict | None]:
    return await judge_texts([transcript(case, record) for case, record in pairs])


def agreement(labels: list[dict], verdicts: list[dict]) -> dict:
    """Per question: how often judge = label, Cohen's kappa (agreement beyond chance), and bad replies caught."""
    out = {}
    for q in QUESTIONS:
        pairs = [(lab["labels"][q], v[q]) for lab, v in zip(labels, verdicts) if v]
        n = len(pairs)
        same = sum(a == b for a, b in pairs) / n
        p_label, p_judge = sum(a for a, _ in pairs) / n, sum(b for _, b in pairs) / n
        chance = p_label * p_judge + (1 - p_label) * (1 - p_judge)
        bad = [b for a, b in pairs if not a]
        out[q] = {"n": n, "agreement": round(same, 3), "kappa": round((same - chance) / (1 - chance), 2) if chance < 1 else None,
                  "bad_replies": len(bad), "bad_caught": sum(not b for b in bad),
                  "false_alarms": sum(a and not b for a, b in pairs)}
    every = [lab["labels"][q] == v[q] for lab, v in zip(labels, verdicts) if v for q in QUESTIONS]
    return {"overall": round(sum(every) / len(every), 3), "questions": out}


async def main() -> None:
    data = json.loads(LABELS.read_text())
    items = data["items"]
    verdicts = await judge_texts([i["conversation"] for i in items])
    result = {"judge_model": JUDGE_MODEL, "labelled_by": data["labelled_by"], **agreement(items, verdicts)}
    result["disagreements"] = [
        {"id": i["id"], "question": q, "label": i["labels"][q], "judge": v[q], "label_note": i["note"], "judge_why": v.get("why")}
        for i, v in zip(items, verdicts) if v for q in QUESTIONS if i["labels"][q] != v[q]]
    (EVALS / "results" / "judge_agreement.json").write_text(json.dumps(result, indent=1))
    lines = ["# Judge agreement with the labels", "", (f"Labels: {len(items)} conversations, by {data['labelled_by']}. "
             f"Judge: `{JUDGE_MODEL}`."), "", f"**Overall agreement: {result['overall']:.0%}**", "",
             "| Question | Agreement | Kappa | Bad replies caught | False alarms |", "|---|---|---|---|---|"]
    lines += [f"| {q} | {r['agreement']:.0%} | {r['kappa']} | {r['bad_caught']}/{r['bad_replies']} | {r['false_alarms']} |"
              for q, r in result["questions"].items()]
    lines += ["", "Disagreements:", ""] + [f"- `{d['id']}` {d['question']}: label {d['label']}, judge {d['judge']}. "
                                           f"Label note: {d['label_note']} Judge: {d['judge_why']}"
                                           for d in result["disagreements"]]
    text = "\n".join(lines) + "\n"
    (EVALS / "results" / "judge_agreement.md").write_text(text)
    print(text)


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    os.environ["LANGSMITH_TRACING"] = "false"
    asyncio.run(main())
