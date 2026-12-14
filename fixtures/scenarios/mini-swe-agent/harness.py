"""Scenario harness for mini-swe-agent (runs with the target's own interpreter).

Applies what Telltale's scanner patch (M08) applies to mini-swe-agent's custom loop:
``telltale.init()`` with the manifest, ``@telltale.capture`` on ``LitellmModel.query`` (with
the ``mswea_query`` parse mapping, D-04) and on ``LocalEnvironment.execute`` (bash). Then it
runs mini-swe-agent's own ``DefaultAgent`` with its stock ``mini.yaml`` config on the task.
Model calls go to the Telltale proxy (OpenAI-compatible) through LiteLLM.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import telltale

SCENARIO_DIR = Path(os.environ["TELLTALE_SCENARIO_DIR"])
RUN = json.loads(Path(os.environ["TELLTALE_SCENARIO_RUN"]).read_text())
os.environ.setdefault("MSWEA_COST_TRACKING", "ignore_errors")
os.environ.setdefault("MSWEA_MODEL_RETRY_STOP_AFTER_ATTEMPT", "1")
os.environ.setdefault("MSWEA_SILENT_STARTUP", "1")

telltale.init(service="mini-swe-agent", manifest=SCENARIO_DIR / "telltale.yaml")

import yaml  # noqa: E402
from minisweagent import package_dir  # noqa: E402
from minisweagent.agents.default import DefaultAgent  # noqa: E402
from minisweagent.environments.local import LocalEnvironment  # noqa: E402
from minisweagent.models.litellm_model import LitellmModel  # noqa: E402

LitellmModel.query = telltale.capture(endpoint="ep_f440df", parse="mswea_query")(LitellmModel.query)
LocalEnvironment.execute = telltale.capture(endpoint="ep_afe8e7", parse="mswea_bash")(
    LocalEnvironment.execute
)


def main() -> int:
    config = yaml.safe_load((Path(package_dir) / "config" / "mini.yaml").read_text())
    agent_cfg = {**config["agent"], "step_limit": RUN["step_cap"], "cost_limit": 0}
    for run in RUN["runs"]:
        model = LitellmModel(
            model_name=f"openai/{RUN['model']}",
            model_kwargs={
                **config.get("model", {}).get("model_kwargs", {}),
                "api_base": os.environ["OPENAI_BASE_URL"],
                "api_key": os.environ["OPENAI_API_KEY"],
            },
            observation_template=config["model"]["observation_template"],
            format_error_template=config["model"]["format_error_template"],
            cost_tracking="ignore_errors",
        )
        env = LocalEnvironment(cwd=str(Path.cwd()), **config.get("environment", {}))
        agent = DefaultAgent(model, env, **agent_cfg)
        with telltale.session(run["session"]):
            result = agent.run(run["args"].get("task", RUN["task"]))
        print(f"[{run['session']}] exit={result.get('exit_status')} steps={agent.n_calls}")
    telltale.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
