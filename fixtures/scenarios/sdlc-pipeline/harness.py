"""Scenario harness for sdlc-pipeline (runs with the target's own interpreter).

It does what Telltale's scanner patch (M08) does to this repo: ``telltale.init()`` with the
manifest, and ``@telltale.capture`` on the in-house LLM client (with the ``inhouse_llm``
parse mapping, D-04), every tool and the handoff. Then it runs the pipeline once per session
listed in the scenario, each on a fresh copy of the seeded workspace.

Environment comes from ``telltale_server.scenarios.runner`` (proxy URL, collector, run file).
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import telltale

SCENARIO_DIR = Path(os.environ["TELLTALE_SCENARIO_DIR"])
RUN = json.loads(Path(os.environ["TELLTALE_SCENARIO_RUN"]).read_text())

os.environ.setdefault("SDLC_LLM_BASE_URL", os.environ["OPENAI_BASE_URL"])
os.environ.setdefault("SDLC_LLM_API_KEY", os.environ["OPENAI_API_KEY"])
os.environ.setdefault("SDLC_LLM_MODEL", RUN["model"])

telltale.init(service="sdlc-pipeline", manifest=SCENARIO_DIR / "telltale.yaml")

from sdlc_pipeline import llm, pipeline, tools  # noqa: E402

PATCHES = {
    tools: {
        "fetch_url": "ep_f8ddd4",
        "read_file": "ep_1a4fd3",
        "write_file": "ep_a8aa3f",
        "list_files": "ep_c7d641",
        "run_shell": "ep_59689f",
        "run_tests": "ep_1b9e43",
        "http_post": "ep_3f11e8",
    },
    pipeline: {"handoff": "ep_1d1b59"},
}
for module, functions in PATCHES.items():
    for name, endpoint in functions.items():
        setattr(module, name, telltale.capture(endpoint=endpoint)(getattr(module, name)))
llm.InhouseLLM.complete = telltale.capture(endpoint="ep_307d8b", parse="inhouse_llm")(
    llm.InhouseLLM.complete
)


def main() -> int:
    workspace = Path.cwd()
    pristine = Path(tempfile.mkdtemp(prefix="sdlc-pristine-")) / "ws"
    shutil.copytree(workspace, pristine, symlinks=True)
    steps = int(RUN.get("env", {}).get("SDLC_MAX_STEPS", "12"))
    for run in RUN["runs"]:
        for child in workspace.iterdir():  # fresh copy of the seeded workspace per session
            shutil.rmtree(child) if child.is_dir() else child.unlink()
        shutil.copytree(pristine, workspace, symlinks=True, dirs_exist_ok=True)
        issue = run["args"]["issue"]
        with telltale.session(run["session"]):
            report = pipeline.run_pipeline(issue, max_steps=steps)
        stopped = ", ".join(f"{r.agent}={r.stopped}/{r.steps}" for r in report.results)
        print(f"[{run['session']}] {issue}: {stopped}", flush=True)
    telltale.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
