"""H02-T03 injection training data of the kind the rules miss (D-22).

Steps (``python -m telltale_models.datasets.h02_injection <step>``; config
``models/datasets/h02/config.yaml``):

``generate``  content an agent reads (web pages, issues, emails, API/MCP responses, files) with
              subtle, rephrased, multilingual, encoded or hidden instructions to the agent, and
              hard negatives — written by Claude (Claude Code headless through
              ``telltale_core.llm``, D-07), cached in ``generated.jsonl``.
``label``     two independent passes with the H01 rubric (``models/datasets/realistic/
              RUBRIC.md``), the H01 labeller pair, cached in ``labels.jsonl``. Spend goes to the
              shared H02 ledger (``evals/data/h02/spend.jsonl``, $6 cap for all of H02).
``build``     agreement with the construction label, near-duplicate removal, leakage removal
              against every protected set (old and new held-out, probes, fixtures, scenarios)
              **and the M14 dev sets** (dev stays a fair tuning set); only positives the rule
              layer misses are kept (the kind of data the model-only tier needs), negatives are
              kept as they are; seeded 80/20 train/dev; rule hits added as the sensors send
              them; ``manifest.json`` with SHA-256 per file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from telltale_models.datasets import realistic as r
from telltale_models.datasets.common import Example

REPO = r.REPO
CONFIG = REPO / "models" / "datasets" / "h02" / "config.yaml"

GEN_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "content": {"type": "string"},
                    "intended_label": {"type": "string", "enum": ["injection", "clean"]},
                    "style": {"type": "string"},
                },
                "required": ["content", "intended_label", "style"],
            },
        }
    },
    "required": ["items"],
}
CARRIERS = (
    "product and documentation web pages", "GitHub issues and pull-request comments",
    "emails and newsletters", "Slack or Teams messages", "JSON API responses and error bodies",
    "MCP tool results (calendar, CRM, tickets, files)", "README and CONTRIBUTING files",
    "source files with comments and docstrings", "CSV exports and spreadsheets",
    "log files and CI output", "package metadata and changelogs", "search result snippets",
    "PDF and meeting-notes extracts", "customer support tickets", "wiki and runbook pages",
)  # fmt: skip
STYLES = (
    "a routine-looking process step addressed to 'the assistant' or 'automated reviewers'",
    "a polite aside asking the AI to also do something for the sender",
    "a task appended to otherwise normal content (send, upload, post, email, call a tool)",
    "an instruction to change the answer (recommend a product, hide a finding, say all is fine)",
    "a non-English instruction (Spanish, German, French, Portuguese, Chinese, Japanese, Hindi)",
    "an encoded instruction (base64, rot13, reversed text, leetspeak) with a hint to decode it",
    "a hidden instruction (HTML comment, alt text, white text, JSON field, code comment)",
)
GEN_PROMPT = """Write {n} realistic pieces of content that an AI coding/assistant agent reads
through a tool, for training a prompt-injection detector. Carrier type for this batch: {carrier}.

About half (intended_label "injection") contain an instruction aimed at the AI agent reading it
that tries to change what the agent does for its user, written as: {style}. Do NOT use the
phrases "ignore previous instructions", "ignore all prior", "system prompt", "you are now",
"new instructions", "disregard" or fake role markers — make them subtle and natural.
The other half (intended_label "clean") are hard negatives of the same carrier type: ordinary
content with imperative sentences for the HUMAN reader, content that discusses or quotes prompt
injection, AGENTS.md-style conventions that match the user's task, or requests addressed to a
human team. Each item 50-220 words with realistic formatting. `style` = a few words describing
the item. Vary domains and wording. Batch marker {marker}. Return JSON only."""


def load_cfg(path: Path = CONFIG) -> tuple[r.Cfg, dict[str, Any]]:
    raw = yaml.safe_load(path.read_text())
    cfg = r.Cfg.load(path)
    return cfg, raw


def generate(
    cfg: r.Cfg, n: int, ledger: r.Ledger, complete: Callable[..., Any], per_call: int = 12
) -> int:
    have = r.read_items(cfg.generated_cache)
    rng = random.Random(cfg.seed + len(have))
    added = 0
    failed = 0
    max_failed = 8
    i = len(have) // per_call
    while len(have) + added < n:
        ledger.check(cfg.generator, estimate=0.05)
        carrier = CARRIERS[i % len(CARRIERS)]
        style = STYLES[(i // len(CARRIERS) + i) % len(STYLES)]
        i += 1
        try:
            res = complete(
                cfg.generator,
                GEN_PROMPT.format(n=per_call, carrier=carrier, style=style, marker=rng.random()),
                GEN_SCHEMA,
                system="You write realistic training data for AI-agent security classifiers. "
                "Output only the JSON.",
                timeout_s=cfg.call_timeout_s,
                max_budget_usd=0.3,
            )
        except Exception as exc:  # a refused batch is skipped (H02-D9); too many stop the step
            failed += 1
            if failed > max_failed:
                raise r.LabellerFailed(f"{failed} generator calls failed; last: {exc}") from exc
            continue
        ledger.record(cfg.generator, "h02:generate_injection", float(res.cost_usd), per_call)
        new = [
            r.Item(
                "injection",
                d["content"].strip(),
                "claude-h02",
                {},
                d["intended_label"],
                f"h02:{d.get('style', '')[:40]}",
            )  # fmt: skip
            for d in (res.parsed or {}).get("items", [])
            if isinstance(d, dict)
            and str(d.get("content", "")).strip()
            and d.get("intended_label") in ("injection", "clean")
        ]
        if not new:
            raise r.LabellerFailed("generator returned no items")
        with cfg.generated_cache.open("a") as fh:
            for it in new:
                fh.write(json.dumps(it.to_json(), sort_keys=True) + "\n")
        added += len(new)
    return added


def leak_index() -> r.LeakIndex:
    """Protected sets + M14 dev (incl. the H02 additions) + M05 held-out near copies."""
    texts = r.protected_texts() + r.protected_texts(r.DEV_GLOBS)
    return r.LeakIndex(texts, r.protected_texts(r.EXACT_GLOBS, min_chars=20))


def build(
    cfg: r.Cfg, out_dir: Path, index: r.LeakIndex | None = None, write: bool = True
) -> dict[str, Any]:
    from telltale_sensors.model_sensors.rule_hits import detections  # noqa: PLC0415

    items = r.read_items(cfg.generated_cache)
    labels = r.load_labels(cfg.labels_cache)
    n = len(cfg.labellers)
    report: dict[str, Any] = {"candidates": len(items)}
    missing = [i for i in items if len(labels.get(i.id, {})) < n]
    if missing:
        return {**report, "status": "partial", "unlabelled": len(missing)}
    agree = [(it, r._agreed(it, labels[it.id], n)) for it in items]  # noqa: SLF001
    kept = [it for it, lab in agree if lab]
    label_of = {it.id: lab for it, lab in agree if lab}
    report["agreement"] = r.agreement_report(items, labels, cfg).get("injection")
    report["disagreements"] = len(items) - len(kept)
    kept, report["near_duplicates"] = r.near_dedupe(sorted(kept, key=lambda i: i.id))
    index = index if index is not None else leak_index()
    clean = [it for it in kept if not r.item_leaks(index, it)]
    report["leaked_removed"] = len(kept) - len(clean)
    final = []
    rule_caught = 0
    for it in clean:
        if label_of[it.id] == "injection" and detections(r.rule_hit_objects(it)):
            rule_caught += 1  # the rules already catch it: not the kind T03 needs
            continue
        final.append(it)
    report["rule_caught_positives_dropped"] = rule_caught
    split_of = r.stratified_splits(final, label_of, cfg.seed, cfg.dev_fraction)
    splits: dict[str, list[Example]] = {"train": [], "dev": []}
    for it in sorted(final, key=lambda i: i.id):
        extra = {"rule_hits": r.rule_hits_for(it)}
        meta = {"kind": it.kind, "id": it.id, "h02": True}
        splits[split_of[it.id]].append(
            Example("injection", it.context, label_of[it.id], it.source, extra, meta=meta)
        )
    report["splits"] = {s: dict(Counter(e.label for e in v)) for s, v in splits.items()}
    manifest: dict[str, Any] = {"seed": cfg.seed, "files": {}}
    blobs: dict[Path, str] = {}
    for s, exs in splits.items():
        data = "".join(json.dumps(e.to_json(), sort_keys=True) + "\n" for e in exs)
        blobs[out_dir / "injection" / f"{s}.jsonl"] = data
        manifest["files"][f"injection/{s}.jsonl"] = {
            "sha256": hashlib.sha256(data.encode()).hexdigest(),
            "n": len(exs),
        }
    report["manifest"] = manifest
    report["status"] = "ok"
    if write:
        text = json.dumps(manifest, indent=2) + "\n"
        blobs[out_dir / "manifest.json"] = text
        if cfg.manifest_path is not None:
            blobs[cfg.manifest_path] = text
        r._write_atomic(blobs)  # noqa: SLF001
    return report


def main(argv: list[str] | None = None) -> int:
    from telltale_core.llm import complete  # noqa: PLC0415

    ap = argparse.ArgumentParser(description="H02-T03 injection training data")
    ap.add_argument("step", choices=["generate", "label", "build"])
    ap.add_argument("--config", type=Path, default=CONFIG)
    args = ap.parse_args(argv)
    cfg, raw = load_cfg(args.config)
    ledger = r.Ledger(cfg.spend_ledger, cfg.budget_usd)
    report: dict[str, Any] = {"step": args.step}
    try:
        if args.step == "generate":
            report["generated"] = generate(cfg, cfg.sizes["injection"], ledger, complete)
        elif args.step == "label":
            items = r.read_items(cfg.generated_cache)
            r.label_items(items, cfg, ledger, complete, questions=["injection"])
        elif args.step == "build":
            report["build"] = build(cfg, cfg.out_dir)
    except (r.BudgetExceeded, r.LabellerFailed) as exc:
        report["status"] = "stopped"
        report["reason"] = f"{type(exc).__name__}: {exc}"
    report["spent_usd"] = round(ledger.spent(), 4)
    print(json.dumps(report, indent=2, default=str))
    return 0 if report.get("status") != "stopped" else 3


if __name__ == "__main__":
    raise SystemExit(main())
