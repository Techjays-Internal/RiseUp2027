"""Check that README.md stays runnable (M15-T01).

Static checks (always):
  * every ``bash``/``sh`` block carries a ``<!-- readme-check: MODE -->`` marker, so no new
    command is silently left out of the check;
  * every ``make <target>`` in the README exists in the Makefile (``make demo-Mxx`` also needs
    ``scripts/demo_mxx.sh``);
  * every relative link and every repo path in inline code exists.

Run mode (``--run``) executes the blocks in README order from the repo root:
  * ``run``  each command line, must exit 0;
  * ``slow`` like ``run``, only with ``--full``;
  * ``serve URL`` starts the block in the background, waits until URL answers, then stops it;
  * ``skip (reason)`` never executed (machine-level installs, writes to user settings, ...).

Usage: ``python scripts/readme_check.py [--readme README.md] [--run] [--full]``.
``scripts/readme_check.sh`` runs it in a fresh clone. Exit 0 = all good, 1 = problems.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import re
import signal
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODES = ("run", "slow", "serve", "skip")
MARKER = re.compile(r"<!--\s*readme-check:\s*(\w+)\s*(.*?)\s*-->")
FENCE = re.compile(r"^```(\S*)\s*$")
MAKE_CALL = re.compile(r"\bmake\s+((?:[A-Za-z_][\w-]*=\S*\s+)*)([A-Za-z][\w.%-]*)")
LINK = re.compile(r"\]\(([^)\s]+)\)")
INLINE = re.compile(r"`([^`\n]+)`")
REPO_PATH = re.compile(r"^\.?[A-Za-z0-9_][\w.-]*(/[\w.-]+)*/?$")
# Paths that are created by setup, a run or a download, not committed.
GENERATED = (
    "models/artifacts",
    "data/",
    "server/static",
    "evals/results/<",
    ".env",
    "telltale.config.yaml",
    "dashboard/node_modules",
    "docs/progress/FINAL_REPORT.md",
)
TOP_DIRS = {
    "core",
    "sdk",
    "bridges",
    "server",
    "sensors",
    "models",
    "scanner",
    "dashboard",
    "cli",
    "fixtures",
    "evals",
    "deploy",
    "scripts",
    "tests",
    "docs",
}


@dataclass
class Block:
    line: int
    lang: str
    mode: str | None
    arg: str
    body: list[str] = field(default_factory=list)

    def commands(self) -> list[str]:
        cmds = []
        for raw in self.body:
            cmd = _strip_comment(raw).strip()
            if cmd:
                cmds.append(cmd)
        return cmds


def _strip_comment(line: str) -> str:
    """Drop a trailing ``# comment`` that is outside quotes."""
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1].isspace()):
            return line[:i]
    return line


def parse_blocks(text: str) -> list[Block]:
    blocks: list[Block] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        m = FENCE.match(lines[i])
        if not m:
            i += 1
            continue
        lang = m.group(1)
        mode, arg = None, ""
        for back in range(i - 1, max(i - 4, -1), -1):
            mm = MARKER.search(lines[back])
            if mm:
                mode, arg = mm.group(1), mm.group(2)
                break
            if lines[back].strip() and not lines[back].lstrip().startswith("<!--"):
                break
        block = Block(line=i + 1, lang=lang, mode=mode, arg=arg)
        i += 1
        while i < len(lines) and not lines[i].startswith("```"):
            block.body.append(lines[i])
            i += 1
        blocks.append(block)
        i += 1
    return blocks


def make_targets(makefile: Path) -> tuple[set[str], list[str]]:
    """Explicit targets and pattern prefixes (``demo-M%`` → ``demo-M``)."""
    targets: set[str] = set()
    patterns: list[str] = []
    for line in makefile.read_text().splitlines():
        m = re.match(r"^([A-Za-z0-9_.%-][^:=\s]*(?:\s+[^:=\s]+)*)\s*:(?!=)", line)
        if not m or line.startswith("\t"):
            continue
        for name in m.group(1).split():
            if name.startswith("."):
                continue
            if "%" in name:
                patterns.append(name.split("%")[0])
            else:
                targets.add(name)
    return targets, patterns


def check_make(text: str, root: Path) -> list[str]:
    problems = []
    makefile = root / "Makefile"
    if not makefile.is_file():
        return ["Makefile is missing"]
    targets, patterns = make_targets(makefile)
    seen: set[str] = set()
    code = [line for b in parse_blocks(text) for line in b.body]
    code += [m.group(1) for m in INLINE.finditer(text)]
    for m in MAKE_CALL.finditer("\n".join(code)):
        target = m.group(2)
        if target in seen or target.endswith(".") or target.lower().endswith("xx"):
            continue  # placeholders like `make demo-Mxx`
        seen.add(target)
        if target in targets:
            continue
        prefix = next((p for p in patterns if target.startswith(p)), None)
        if prefix is None:
            problems.append(f"make target `{target}` is not in the Makefile")
            continue
        if prefix in ("demo-M", "demo-H"):
            script = root / "scripts" / f"demo_{target[5:].lower()}.sh"
            if not script.is_file():
                problems.append(f"`make {target}` needs {script.relative_to(root)}, missing")
    return problems


def _generated(path: str) -> bool:
    return any(path.startswith(g) for g in GENERATED)


def check_paths(text: str, root: Path) -> list[str]:
    problems = []
    for m in LINK.finditer(text):
        target = m.group(1)
        if re.match(r"^[a-z]+:", target) or target.startswith("#"):
            continue
        path = target.split("#")[0]
        if path and not _generated(path) and not (root / path).exists():
            problems.append(f"link target `{path}` does not exist")
    for m in INLINE.finditer(text):
        token = m.group(1).strip()
        if " " in token or "<" in token or not REPO_PATH.match(token) or "/" not in token:
            continue
        if token.split("/")[0] not in TOP_DIRS or _generated(token):
            continue
        if not (root / token).exists():
            problems.append(f"path `{token}` does not exist")
    return sorted(set(problems))


def check_markers(blocks: list[Block]) -> list[str]:
    problems = []
    for b in blocks:
        if b.lang not in ("bash", "sh", "shell"):
            continue
        if b.mode is None:
            problems.append(
                f"line {b.line}: bash block without a <!-- readme-check: MODE --> marker"
            )
        elif b.mode not in MODES:
            problems.append(f"line {b.line}: unknown readme-check mode {b.mode!r}")
        elif b.mode == "serve" and not b.arg.startswith("http"):
            problems.append(f"line {b.line}: serve needs a URL to wait for")
    return problems


def static_check(readme: Path, root: Path) -> list[str]:
    if not readme.is_file():
        return [f"{readme} is missing"]
    text = readme.read_text()
    return check_markers(parse_blocks(text)) + check_make(text, root) + check_paths(text, root)


def _answers(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as resp:  # noqa: S310 (local URL from README)
            return resp.status < 500
    except Exception:
        return False


def run_blocks(blocks: list[Block], root: Path, *, full: bool, timeout_s: float) -> list[str]:
    problems = []
    env = dict(os.environ, TELLTALE__DEMO__OPEN_BROWSER="false")
    for b in blocks:
        if b.lang not in ("bash", "sh", "shell") or b.mode in (None, "skip"):
            continue
        if b.mode == "slow" and not full:
            print(f"[readme-check] skip (slow, use --full): line {b.line}", flush=True)
            continue
        if b.mode == "serve":
            cmd = " && ".join(b.commands())
            print(f"[readme-check] serve: {cmd} (wait for {b.arg})", flush=True)
            t0 = time.monotonic()
            proc = subprocess.Popen(  # noqa: S602 (README command, by design)
                cmd, shell=True, cwd=root, env=env, start_new_session=True
            )
            ok = False
            while time.monotonic() - t0 < timeout_s:
                if _answers(b.arg):
                    ok = True
                    break
                if proc.poll() is not None:
                    break
                time.sleep(2)
            try:
                os.killpg(proc.pid, signal.SIGINT)
                proc.wait(timeout=60)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)
            took = time.monotonic() - t0
            status = "ok" if ok else "FAILED"
            print(f"[readme-check] {status} serve ({took:.0f}s): {cmd}", flush=True)
            if not ok:
                problems.append(f"line {b.line}: `{cmd}` never answered at {b.arg}")
            continue
        for cmd in b.commands():
            print(f"[readme-check] run: {cmd}", flush=True)
            t0 = time.monotonic()
            try:
                rc = subprocess.run(  # noqa: S602 (README command, by design)
                    cmd, shell=True, cwd=root, env=env, timeout=timeout_s
                ).returncode
            except subprocess.TimeoutExpired:
                rc = -1
            took = time.monotonic() - t0
            print(
                f"[readme-check] {'ok' if rc == 0 else 'FAILED'} ({took:.0f}s): {cmd}", flush=True
            )
            if rc != 0:
                problems.append(f"line {b.line}: `{cmd}` exited {rc}")
    return problems


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument(
        "--readme", type=Path, default=None, help="README to check (default: ROOT/README.md)"
    )
    p.add_argument("--root", type=Path, default=ROOT, help="repo root the README refers to")
    p.add_argument("--run", action="store_true", help="execute the run/serve blocks")
    p.add_argument("--full", action="store_true", help="also execute slow blocks")
    p.add_argument("--timeout", type=float, default=1800.0, help="seconds per command")
    args = p.parse_args(argv)
    root = args.root.resolve()
    readme = args.readme or root / "README.md"
    problems = static_check(readme, root)
    if not problems and args.run:
        blocks = parse_blocks(readme.read_text())
        problems = run_blocks(blocks, root, full=args.full, timeout_s=args.timeout)
    for problem in problems:
        print(f"[readme-check] PROBLEM {problem}")
    print(f"[readme-check] {'FAILED' if problems else 'passed'}: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
