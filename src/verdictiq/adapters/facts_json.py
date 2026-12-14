"""Facts-JSON adapter: the extractor plug point for VerdictIQ.

VerdictIQ does not read PDFs itself. Each case is a folder of *already extracted
facts*: JSON files that are plain ``model_dump(mode="json")`` dumps of the models
in :mod:`verdictiq.models`::

    contract*.json        0..n  Contract
    amendment_*.json      0..n  Amendment
    credit_note_*.json    0..n  CreditNote
    invoice.json          1     Invoice   (required)
    ledger.json           0..1  list[LedgerEntry]
    expected.json         0..1  Expected  (ground truth for evaluation only)

Any extractor -- OCR + templates, an IDP service, or an LLM extraction step --
plugs in here simply by emitting this JSON shape into a case folder. Everything
downstream (rules, investigation, verdicts) only sees the validated models and
the ``Fact``/``Source`` provenance produced by :func:`facts`.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, TypeAdapter, ValidationError

from verdictiq.models import (
    Amendment,
    CaseBundle,
    Contract,
    CreditNote,
    Document,
    Expected,
    Fact,
    Invoice,
    LedgerEntry,
    Source,
)

REPO_ROOT = Path(__file__).parents[3]

PACK_CASE_DIRS: dict[str, Path] = {
    "freight_ratecard": REPO_ROOT / "data" / "cases" / "freight",
}

# Case suites per pack, in listing order. "golden" = the seeded synthetic set; "qa" = the independent
# QA suite (hand-written, expectations set before running); "harness" = the harness cases.
# "dev" (alias "all") = golden + qa + harness, the set the agent is tuned on. "heldout" = the held-out
# set, run only once at the end; it is NOT part of "all"/"dev" so tuning runs can never touch it.
PACK_SUITES: dict[str, dict[str, Path]] = {
    "freight_ratecard": {
        "golden": REPO_ROOT / "data" / "cases" / "freight",
        "qa": REPO_ROOT / "data" / "cases" / "freight_qa",
        "harness": REPO_ROOT / "data" / "cases" / "freight_harness",
        "heldout": REPO_ROOT / "data" / "cases" / "freight_heldout",
    },
}
HELDOUT_SUITES = ("heldout",)
SUITES = ("golden", "qa", "harness", "dev", "heldout", "all")

M = TypeVar("M", bound=BaseModel)


class CaseLoadError(Exception):
    """Raised when a case folder cannot be loaded (missing invoice, bad JSON, schema errors)."""


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CaseLoadError(f"{path}: invalid JSON ({exc})") from exc
    except OSError as exc:
        raise CaseLoadError(f"{path}: cannot read file ({exc})") from exc


def _load_model(path: Path, model: type[M]) -> M:
    try:
        return model.model_validate(_read_json(path))
    except ValidationError as exc:
        raise CaseLoadError(f"{path}: does not match {model.__name__} schema:\n{exc}") from exc


def load_case(case_dir: Path) -> CaseBundle:
    """Load and validate every extracted-facts file in ``case_dir`` into a CaseBundle."""
    case_dir = Path(case_dir)
    if not case_dir.is_dir():
        raise CaseLoadError(f"{case_dir}: case folder does not exist")
    invoice_path = case_dir / "invoice.json"
    if not invoice_path.is_file():
        raise CaseLoadError(f"{case_dir}: missing required invoice.json")

    invoice = _load_model(invoice_path, Invoice)
    contracts = [_load_model(p, Contract) for p in sorted(case_dir.glob("contract*.json"))]
    amendments = [_load_model(p, Amendment) for p in sorted(case_dir.glob("amendment_*.json"))]
    credit_notes = [_load_model(p, CreditNote) for p in sorted(case_dir.glob("credit_note_*.json"))]

    ledger: list[LedgerEntry] = []
    ledger_path = case_dir / "ledger.json"
    if ledger_path.is_file():
        try:
            ledger = TypeAdapter(list[LedgerEntry]).validate_python(_read_json(ledger_path))
        except ValidationError as exc:
            raise CaseLoadError(f"{ledger_path}: does not match list[LedgerEntry] schema:\n{exc}") from exc

    try:
        return CaseBundle(
            case_id=case_dir.name,
            invoice=invoice,
            contracts=contracts,
            amendments=amendments,
            credit_notes=credit_notes,
            ledger=ledger,
        )
    except ValidationError as exc:  # pragma: no cover - parts already validated
        raise CaseLoadError(f"{case_dir}: invalid case bundle:\n{exc}") from exc


def load_expected(case_dir: Path) -> Expected | None:
    """Return the case's expected.json (ground truth) or None if absent."""
    path = Path(case_dir) / "expected.json"
    if not path.is_file():
        return None
    return _load_model(path, Expected)


def documents(bundle: CaseBundle) -> list[Document]:
    """Document graph: invoice -> contract (by contract_number) -> amendments -> credit notes."""
    inv = bundle.invoice
    docs: list[Document] = []

    contract_ids = [c.doc_id for c in bundle.contracts if c.contract_number == inv.contract_number]
    docs.append(Document(doc_id=inv.doc_id, doc_type="invoice", links_to=contract_ids))

    for c in bundle.contracts:
        links = [a.doc_id for a in bundle.amendments if a.contract_number == c.contract_number]
        links += [cn.doc_id for cn in bundle.credit_notes if cn.contract_number == c.contract_number]
        docs.append(Document(doc_id=c.doc_id, doc_type="contract", links_to=links))

    for a in bundle.amendments:
        links = [c.doc_id for c in bundle.contracts if c.contract_number == a.contract_number]
        docs.append(Document(doc_id=a.doc_id, doc_type="amendment", links_to=links))

    for cn in bundle.credit_notes:
        links = [inv.doc_id] if cn.invoice_number == inv.invoice_number else []
        links += [c.doc_id for c in bundle.contracts if c.contract_number == cn.contract_number]
        docs.append(Document(doc_id=cn.doc_id, doc_type="credit_note", links_to=links))

    if bundle.ledger:
        docs.append(Document(doc_id="ledger", doc_type="ledger", links_to=[]))
    return docs


def _fact(name: str, value: Any, doc_id: str, field: str, page: int = 1) -> Fact:
    return Fact(
        name=name,
        value=value,
        source=Source(doc_id=doc_id, page=page, field=field, raw_text=None if value is None else str(value)),
    )


def facts(bundle: CaseBundle) -> list[Fact]:
    """Flatten the bundle into provenance-carrying Facts (doc, page, field, raw text)."""
    out: list[Fact] = []
    inv = bundle.invoice
    for f in ("invoice_number", "vendor", "buyer", "invoice_date", "contract_number", "currency", "tax", "total"):
        val = getattr(inv, f)
        out.append(_fact(f"invoice.{f}", val.isoformat() if f == "invoice_date" else val, inv.doc_id, f))
    for ln in inv.lines:
        for f in ("lane", "service", "quantity", "rate", "amount"):
            out.append(_fact(f"invoice.line.{ln.line_id}.{f}", getattr(ln, f), inv.doc_id,
                             f"lines[{ln.line_id}].{f}", ln.page))

    for c in bundle.contracts:
        for f in ("contract_number", "vendor", "buyer", "effective_from", "effective_to"):
            val = getattr(c, f)
            out.append(_fact(f"contract.{c.contract_number}.{f}",
                             val.isoformat() if hasattr(val, "isoformat") else val, c.doc_id, f))
        for r in c.rates:
            out.append(Fact(
                name=f"contract.{c.contract_number}.rate.{r.lane}.{r.service}",
                value=r.rate,
                source=Source(doc_id=c.doc_id, page=r.page, field=f"rates[{r.line_id}].rate",
                              raw_text=f"{r.clause}: {r.lane} {r.service} {r.currency} {r.rate:.2f} per {r.unit}"),
            ))

    for a in bundle.amendments:
        out.append(_fact(f"amendment.{a.amendment_number}.effective_date", a.effective_date.isoformat(),
                         a.doc_id, "effective_date"))
        for r in a.rates:
            out.append(Fact(
                name=f"amendment.{a.amendment_number}.rate.{r.lane}.{r.service}",
                value=r.rate,
                source=Source(doc_id=a.doc_id, page=r.page, field=f"rates[{r.line_id}].rate",
                              raw_text=f"{r.clause}: {r.lane} {r.service} {r.currency} {r.rate:.2f} "
                                       f"effective {a.effective_date.isoformat()}"),
            ))

    for cn in bundle.credit_notes:
        out.append(Fact(
            name=f"credit_note.{cn.credit_note_number}.amount",
            value=cn.amount,
            source=Source(doc_id=cn.doc_id, page=1, field="amount",
                          raw_text=f"Credit {cn.amount:.2f} against {cn.invoice_number}"
                                   f"{' line ' + cn.line_id if cn.line_id else ''}: {cn.reason}"),
        ))
    return out


def _case_dirs(base: Path) -> list[Path]:
    if not base.is_dir():
        return []
    return sorted(p for p in base.iterdir() if p.is_dir() and (p / "invoice.json").is_file())


def list_cases(pack_id: str, suite: str = "all") -> list[Path]:
    """Sorted case folders for a pack (folders containing invoice.json).

    ``suite``: "golden" (data/cases/freight), "qa" (data/cases/freight_qa), "harness", "heldout"
    (data/cases/freight_heldout, run once at the end), or "dev" / "all" (golden, qa, harness in that
    order; both exclude heldout). Unknown suite -> ValueError; unknown pack -> CaseLoadError.
    """
    if suite not in SUITES:
        raise ValueError(f"unknown suite '{suite}' (known: {', '.join(SUITES)})")
    if pack_id not in PACK_CASE_DIRS:
        raise CaseLoadError(f"unknown pack '{pack_id}' (known: {sorted(PACK_CASE_DIRS)})")
    suites = PACK_SUITES.get(pack_id, {"golden": PACK_CASE_DIRS[pack_id]})
    names = [n for n in suites if n not in HELDOUT_SUITES] if suite in ("all", "dev") else [suite]
    out: list[Path] = []
    for name in names:
        if name in suites:
            out += _case_dirs(suites[name])
    return out
