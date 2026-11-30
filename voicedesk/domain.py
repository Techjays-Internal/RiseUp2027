"""Loads a domain pack from domains/<name>/.

A domain pack is a folder with:
  domain.yaml        name, languages, greetings, outcome codes, simulated clock
  prompt.md          domain knowledge and policies for the agent
  tools.py           tools declared with @tool, plus identify_caller(db, phone) and,
                     optionally, demo_callers(db) for the browser call page
  seed.py            builds data/<name>.db with synthetic data
  evals/cases.json   eval cases for this domain
Nothing domain-specific lives in voicedesk/.
"""
from __future__ import annotations

import importlib
import shutil
import sqlite3
import tempfile
from dataclasses import dataclass
from pathlib import Path

import yaml

from .config import ROOT
from .tools import ToolSpec, collect_tools


@dataclass
class Domain:
    name: str
    root: Path
    config: dict
    prompt: str
    tools: list[ToolSpec]
    module: object

    @property
    def db_path(self) -> Path:
        return self.root / "data" / f"{self.name}.db"

    @property
    def languages(self) -> dict[str, str]:
        return self.config["languages"]["supported"]

    def tool(self, name: str) -> ToolSpec | None:
        return next((t for t in self.tools if t.name == name), None)

    def ensure_db(self) -> None:
        if not self.db_path.exists():
            importlib.import_module(f"domains.{self.name}.seed").build(self.db_path)

    def connect(self, scratch: bool = False) -> sqlite3.Connection:
        """Open the domain database. scratch=True works on a throwaway copy, so eval
        cases and demo calls never change the seeded data or each other."""
        self.ensure_db()
        path = self.db_path
        if scratch:
            tmp = Path(tempfile.mkdtemp(prefix=f"{self.name}-")) / path.name
            shutil.copy(path, tmp)
            path = tmp
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def identify_caller(self, db: sqlite3.Connection, phone: str | None) -> dict:
        return self.module.identify_caller(db, phone) if phone else {"known": False}

    def demo_callers(self, db: sqlite3.Connection) -> list[dict]:
        """Sample caller IDs for the call page: [{phone, names, places, preferred_language}]."""
        fn = getattr(self.module, "demo_callers", None)
        return fn(db) if fn else []


def load_domain(name: str) -> Domain:
    root = ROOT / "domains" / name
    if not (root / "domain.yaml").exists():
        raise SystemExit(f"No domain pack at {root} (set DOMAIN in .env)")
    module = importlib.import_module(f"domains.{name}.tools")
    return Domain(
        name=name,
        root=root,
        config=yaml.safe_load((root / "domain.yaml").read_text()),
        prompt=(root / "prompt.md").read_text(),
        tools=collect_tools(module),
        module=module,
    )
