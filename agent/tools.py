"""The linking agent's tools: what they do, their argument schemas, and the load store behind them.

  search_loads(...)            read   find loads by trailer, PO, pickup or load number, sender org, material, dates
  get_load(load_id)            read   one load's record and the subjects of emails already linked to it
  link_email_to_load(...)      WRITE  ends the run with a proposal; it runs only after a person confirms (harness.py)
  report_no_match(reason)      ends the run: no load fits well enough

Every argument set is validated with pydantic before anything runs, and a bad one goes back to the model as
an error it can fix. The store is called through `safe_call`: a timeout, retries with backoff, and a check
that what came back has the expected shape. Records leave this module masked: companies become keyed
org_ codes, site contacts are dropped, and free-text notes go through the same masking as emails.
"""

from __future__ import annotations

import concurrent.futures as cf
import json
import os
import random
import re
import time
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from pipeline.mask import mask_text, org_code

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOAD_ID = re.compile(r"^BS-\d{7}$")


def norm(x: str) -> str:
    """Numbers compare without punctuation or case: 'NP-88131' == 'np88131', '#5916' == '5916'."""
    return re.sub(r"[^0-9a-z]", "", (x or "").lower())


# ---------------------------------------------------------------- argument schemas

class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SearchArgs(_Args):
    number: Optional[str] = Field(None, description="any trailer, PO, pickup or load number from the email")
    sender_org: Optional[str] = Field(None, description="the email's sender code, org_xxxxxxxx")
    material: Optional[str] = Field(None, description="material word, e.g. OCC, film, cullet, shredded")
    date_from: Optional[str] = Field(None, description="pickup date on or after, YYYY-MM-DD")
    date_to: Optional[str] = Field(None, description="pickup date on or before, YYYY-MM-DD")
    include_closed: bool = False

    @field_validator("sender_org")
    @classmethod
    def _org(cls, v):
        if v and not re.fullmatch(r"org_[0-9a-f]{8}|org_none", v):
            raise ValueError("sender_org must be the org_ code shown in the email header, e.g. org_3f9a1c2b")
        return v

    @field_validator("material")
    @classmethod
    def _material(cls, v):
        if v and re.search(r"\d", v):
            raise ValueError(f"material is a word like OCC, film or cullet; {v!r} looks like a number: "
                             "put trailer, PO, pickup and load numbers in `number`")
        return v

    @field_validator("date_from", "date_to")
    @classmethod
    def _date(cls, v):
        if v and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            raise ValueError("dates must be YYYY-MM-DD")
        return v

    @field_validator("number")
    @classmethod
    def _number(cls, v):
        if v is not None and len(norm(v)) < 3:
            raise ValueError("number must have at least 3 letters or digits")
        return v

    @model_validator(mode="after")
    def _some(self):
        if not any([self.number, self.sender_org, self.material, self.date_from, self.date_to]):
            raise ValueError("give at least one of number, sender_org, material, date_from, date_to")
        return self


class GetLoadArgs(_Args):
    load_id: str

    @field_validator("load_id")
    @classmethod
    def _id(cls, v):
        if not LOAD_ID.fullmatch(v):
            raise ValueError("load_id looks like BS-1004201 (BS- and 7 digits)")
        return v


class LinkArgs(GetLoadArgs):
    reason: str = Field(..., min_length=5, max_length=400)
    confidence: Literal["high", "medium"] = "high"


class NoMatchArgs(_Args):
    reason: str = Field(..., min_length=1, max_length=400)


ARGS = {"search_loads": SearchArgs, "get_load": GetLoadArgs, "link_email_to_load": LinkArgs,
        "report_no_match": NoMatchArgs}
READ_TOOLS = {"search_loads", "get_load"}
FINISH_TOOLS = {"link_email_to_load", "report_no_match"}
WRITE_TOOLS = {"link_email_to_load"}

DESCRIPTIONS = {
    "search_loads": "Find loads (Buy/Sells). Search by one identifying number from the email first (trailer, PO, pickup "
                    "or load number). With no number, use sender_org plus material and/or a date range. Open loads only "
                    "unless include_closed is true. Returns at most 5 loads.",
    "get_load": "Get one load's full record, including subjects of emails already linked to it.",
    "link_email_to_load": "Finish: propose linking this email to a load you saw in a tool result. A person confirms "
                          "before anything is saved.",
    "report_no_match": "Finish: no open load fits, or more than one fits and the email does not say which.",
}


def tool_specs() -> list[dict]:
    """OpenAI-format tool list, generated from the same pydantic schemas used to validate the calls."""
    out = []
    for name, model in ARGS.items():
        schema = model.model_json_schema()
        schema.pop("title", None)
        for p in schema.get("properties", {}).values():
            p.pop("title", None)
            if "anyOf" in p:                       # Optional[str] -> plain string for small models
                p.update(type="string"); p.pop("anyOf"); p.pop("default", None)
        out.append({"type": "function", "function": {"name": name, "description": DESCRIPTIONS[name],
                                                      "parameters": schema}})
    return out


# ---------------------------------------------------------------- the load store (stands in for the portal API)

class LoadStore:
    """Load records from a JSON file, plus links confirmed by a person (persisted to `links_path`)."""

    def __init__(self, path: str = os.path.join(ROOT, "examples", "loads.json"), links_path: str | None = None):
        self.loads = {r["load_id"]: r for r in json.load(open(path, encoding="utf-8"))["loads"]}
        self.links_path = links_path
        self.links: list[dict] = []
        if links_path and os.path.exists(links_path):
            self.links = json.load(open(links_path, encoding="utf-8"))

    def search(self, a: SearchArgs) -> list[dict]:
        """Exact search; if a `number` finds nothing, also try each number found inside it, since a small model
        sometimes passes a file name or a phrase ('ticket_trailer_7702', 'trailer #5916')."""
        rows = self._search(a)
        if not rows and a.number:
            seen = set()
            for tok in NUMBER.findall(a.number):
                if norm(tok) != norm(a.number):
                    rows += [r for r in self._search(a.model_copy(update={"number": tok})) if r["load_id"] not in seen]
                    seen.update(r["load_id"] for r in rows)
        return rows

    def _search(self, a: SearchArgs) -> list[dict]:
        out = []
        for r in self.loads.values():
            if r["status"] != "open" and not a.include_closed:
                continue
            if a.number:
                n = norm(a.number)
                nums = [r["load_id"], r["po"], r["pickup_no"], *r["trailers"]]
                if not any(n == norm(x) or (len(n) >= 4 and norm(x).endswith(n)) for x in nums if x):
                    continue
            if a.sender_org and a.sender_org not in {org_code(r[k]) for k in ("customer", "hauler", "outlet")}:
                continue
            if a.material and not any(w in r["material"].lower() for w in a.material.lower().split()):
                continue
            if a.date_from and r["pickup_date"] < a.date_from:
                continue
            if a.date_to and r["pickup_date"] > a.date_to:
                continue
            out.append(r)
        return out

    def get(self, load_id: str) -> dict | None:
        r = self.loads.get(load_id)
        if r is None:
            return None
        return {**r, "linked_email_subjects": [l["subject"] for l in self.links if l["load_id"] == load_id][-5:]}

    def link(self, load_id: str, email_masked: dict, reason: str) -> dict:
        """The one write. Only harness.confirm_and_link calls it, after a person said yes."""
        rec = {"load_id": load_id, "subject": email_masked.get("subject", ""), "date": email_masked.get("date", ""),
               "sender": email_masked.get("sender", ""), "reason": reason, "linked_at": time.strftime("%Y-%m-%d %H:%M")}
        self.links.append(rec)
        if self.links_path:
            os.makedirs(os.path.dirname(self.links_path) or ".", exist_ok=True)
            json.dump(self.links, open(self.links_path, "w", encoding="utf-8"), indent=1)
        return rec


class FaultyStore(LoadStore):
    """For the 'kill a tool' tests: the backend is down, slow, returns malformed data, returns nothing,
    or fails only sometimes ('flaky', recovered by a retry)."""

    def __init__(self, mode: str, *a, slow_s: float = 8.0, **k):
        super().__init__(*a, **k)
        self.mode, self.calls, self.slow_s = mode, 0, slow_s

    def _fault(self):
        self.calls += 1
        if self.mode == "down":
            raise ConnectionError("load service unreachable")
        if self.mode == "slow":
            time.sleep(self.slow_s)
        if self.mode == "flaky" and self.calls % 2 == 1:
            raise ConnectionError("load service reset the connection")

    def search(self, a):
        self._fault()
        if self.mode == "malformed":
            return "<html>502 Bad Gateway</html>"            # type: ignore[return-value]
        if self.mode == "empty":
            return []
        return super().search(a)

    def get(self, load_id):
        self._fault()
        if self.mode == "malformed":
            return {"unexpected": True}
        if self.mode == "empty":
            return None
        return super().get(load_id)


# ---------------------------------------------------------------- what the model sees

def public(r: dict) -> dict:
    """A record as the model sees it: no contacts, companies as org_ codes, notes masked."""
    return {"load_id": r["load_id"], "status": r["status"], "customer_org": org_code(r["customer"]),
            "hauler_org": org_code(r["hauler"]), "outlet_org": org_code(r["outlet"]), "material": r["material"],
            "pickup_site": r["pickup_site"], "delivery_site": r["delivery_site"], "trailers": r["trailers"],
            "po": r["po"], "pickup_no": r["pickup_no"], "pickup_date": r["pickup_date"],
            "delivery_date": r["delivery_date"],
            **({"notes": mask_text(r["notes"])} if r.get("notes") else {}),
            **({"linked_email_subjects": r["linked_email_subjects"]} if r.get("linked_email_subjects") else {})}


REQUIRED = {"load_id", "status", "customer", "hauler", "outlet", "material", "trailers", "po", "pickup_no", "pickup_date"}


def _check_record(r: Any) -> dict:
    if not isinstance(r, dict) or not REQUIRED <= r.keys():
        raise TypeError("load service returned malformed data")
    return r


NUMBER = re.compile(r"\bBS-\d{7}\b|\b[A-Z]{1,3}-?\d{3,6}\b|(?<![\d/:.$])\d{4,7}(?![\d/:])")


def numbers_in(m: dict) -> set[str]:
    """Number-like tokens in a (masked) email: load, PO, pickup and trailer numbers, also in file names."""
    return set(NUMBER.findall(" ".join([m.get("subject", ""), m.get("body", ""), *(m.get("files") or [])])))


def number_points_to(store: "LoadStore", m: dict, load_id: str, timeout_s: float = 5.0) -> bool:
    """True if some number in the email finds exactly this load among open loads."""
    for tok in sorted(numbers_in(m)):
        rows, err, _ = safe_call(store.search, SearchArgs(number=tok), timeout_s=timeout_s, retries=0)
        if not err and isinstance(rows, list) and [r.get("load_id") for r in rows if isinstance(r, dict)] == [load_id]:
            return True
    return False


def conflicts(store: "LoadStore", m: dict, load_id: str, timeout_s: float = 5.0, retries: int = 2) -> dict[str, str]:
    """Numbers in the email that belong to a DIFFERENT open load than `load_id`: {number: other load}.
    A link with a conflict is refused: the email may be about two loads, or the model picked the wrong one.
    Fails closed: a number that cannot be looked up (service down after retries, bad data) counts as a
    conflict ("unverified"), so a broken service can never wave a link through."""
    out = {}
    for tok in sorted(numbers_in(m)):
        rows, err, _ = safe_call(store.search, SearchArgs(number=tok), timeout_s=timeout_s, retries=retries)
        if err or not isinstance(rows, list) or not all(isinstance(r, dict) and "load_id" in r for r in rows):
            out[tok] = "unverified (the load service failed)"
            continue
        ids = {r["load_id"] for r in rows}
        if ids and load_id not in ids:
            out[tok] = sorted(ids)[0]
    return out


def error(kind: str, message: str, fix: str) -> dict:
    """The shape every tool error takes: something the model can act on, never a stack trace."""
    return {"ok": False, "error": kind, "message": message, "what_to_do": fix}


def safe_call(fn, *args, timeout_s: float = 5.0, retries: int = 2, backoff_s: float = 0.5):
    """Call the backend with a timeout and retries (exponential backoff with a little jitter).
    Returns (value, None, attempts) or (None, error_dict, attempts)."""
    last = None
    for i in range(retries + 1):
        ex = cf.ThreadPoolExecutor(max_workers=1)
        try:
            return ex.submit(fn, *args).result(timeout=timeout_s), None, i + 1
        except cf.TimeoutError:
            last = f"timed out after {timeout_s:.0f} s"
        except (ConnectionError, OSError) as e:
            last = str(e) or type(e).__name__
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
        if i < retries:
            time.sleep(backoff_s * 2 ** i * (1 + random.random() * 0.2))
    return None, error("tool_unavailable", f"the load service failed {retries + 1} times ({last})",
                       "do not retry; if you cannot decide without it, call report_no_match and say the service was down"), retries + 1


def run_read_tool(store: LoadStore, name: str, args: BaseModel, timeout_s: float, retries: int) -> tuple[dict, int]:
    """Run search_loads or get_load. Returns (result for the model, attempts)."""
    if name == "search_loads":
        val, err, n = safe_call(store.search, args, timeout_s=timeout_s, retries=retries)
        if err:
            return err, n
        try:
            rows = [_check_record(r) for r in (val if isinstance(val, list) else _bad())]
        except TypeError as e:
            return error("bad_tool_output", str(e), "do not retry the same call; report_no_match if you cannot decide"), n
        if not rows:
            return {"ok": True, "count": 0, "loads": [],
                    "note": "no load matched; try one other identifier, or report_no_match"}, n
        return {"ok": True, "count": len(rows), "loads": [public(r) for r in rows[:5]],
                **({"note": f"{len(rows) - 5} more not shown; narrow the search"} if len(rows) > 5 else {})}, n
    val, err, n = safe_call(store.get, args.load_id, timeout_s=timeout_s, retries=retries)
    if err:
        return err, n
    if val is None:
        return error("not_found", f"no load {args.load_id}", "use a load_id from a search_loads result"), n
    try:
        return {"ok": True, "load": public(_check_record(val))}, n
    except TypeError as e:
        return error("bad_tool_output", str(e), "do not retry the same call; report_no_match if you cannot decide"), n


def _bad():
    raise TypeError("load service returned malformed data")


def validate(name: str, raw_args: str | dict) -> tuple[BaseModel | None, dict | None]:
    """Parse and validate one tool call. Returns (args, None) or (None, error for the model)."""
    if name not in ARGS:
        return None, error("unknown_tool", f"there is no tool {name!r}", f"use one of: {', '.join(ARGS)}")
    try:
        data = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args or {})
        if not isinstance(data, dict):
            raise ValueError("arguments must be a JSON object")
    except (ValueError, TypeError) as e:
        return None, error("bad_arguments", f"arguments are not valid JSON: {e}", "send a JSON object")
    data = {k: v for k, v in data.items() if v not in (None, "")}       # small models send empty optionals
    try:
        return ARGS[name](**data), None
    except ValidationError as e:
        msgs = "; ".join(f"{'.'.join(map(str, x['loc'])) or 'arguments'}: {x['msg']}" for x in e.errors())
        return None, error("bad_arguments", msgs, "fix the arguments and call again")
