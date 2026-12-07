"""Fault injection for golden cases: break a tool, the input data or a setting for one case.

A case may carry any of:
  "fault":  {"tool": NAME, "kind": "raise" | "timeout" | "flaky"}   tool raises / hangs / fails once
  "data":   "empty" | "malformed"                                  a broken copy of the dataset
  "config": {"MAX_COST_USD": 0.0001, ...}                           settings overridden for this case
The agent code is unchanged; faults are patched in from outside, like a real failure would arrive.
"""

import contextlib
import csv
import json
import shutil
import time
from pathlib import Path
from unittest import mock

from gst_recon import config
from gst_recon.agent.toolkit import Toolkit


def _broken(name: str, kind: str):
    original = getattr(Toolkit, name)
    calls = {"n": 0}

    def tool(self, **kwargs):
        calls["n"] += 1
        if kind == "raise":
            raise RuntimeError("simulated failure reading the reconciliation store")
        if kind == "timeout":
            time.sleep(config.TOOL_TIMEOUT_S + 1)
        if kind == "flaky" and calls["n"] == 1:
            raise OSError("simulated transient I/O error")
        return original(self, **kwargs)

    return tool


def _data_variant(base: Path, kind: str) -> Path:
    out = base / "faults" / kind
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    with open(base / "purchase_register.csv", newline="") as f:
        reader = csv.DictReader(f)
        fields, rows = reader.fieldnames, list(reader)
    doc = json.loads((base / "gstr2b.json").read_text())
    if kind == "empty":
        rows, doc["data"]["docdata"]["b2b"] = [], []
    elif kind == "malformed":
        rows[4]["taxable_value"] = "12,34O.00"  # comma and a letter O: a typical hand-edit in Excel
    with open(out / "purchase_register.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    (out / "gstr2b.json").write_text(json.dumps(doc))
    return out


@contextlib.contextmanager
def injected(case: dict, data_dir: Path):
    """Apply the case's faults; yields the data directory to run against."""
    with contextlib.ExitStack() as stack:
        for key, value in case.get("config", {}).items():
            stack.enter_context(mock.patch.object(config, key, value))
        if fault := case.get("fault"):
            stack.enter_context(mock.patch.object(Toolkit, fault["tool"], _broken(fault["tool"], fault["kind"])))
        yield _data_variant(data_dir, case["data"]) if case.get("data") else data_dir
