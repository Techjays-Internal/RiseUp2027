"""A simulated BOS for offline runs: the state the incident's recordings describe, which runbook steps
change. A live backend would implement the same check() and act() over SSM/docker on the host (D69)."""
import json, pathlib


class SimBackend:
    def __init__(self, incident_dir=None, fail_on=None):
        self.fail_on = fail_on or set()            # action names that raise, for rollback tests
        self.state = {"services": {}, "deploys": [], "keys": {"brain": {"rpm": 60}},
                      "aliases": {"gemini": "gemini-2.5-flash"}, "config": {}}
        if incident_dir:
            d = pathlib.Path(incident_dir)
            for p in (d / "logs").glob("*.log"):
                if p.stem not in ("host",):
                    self.state["services"][p.stem] = {"running": True}
            self.state["deploys"] = json.loads((d / "deploys.json").read_text(encoding="utf-8"))
            for dep in self.state["deploys"]:
                if not dep["service"].startswith(("ssm:", "sg-", "code-sync")) and " " not in dep["service"]:
                    self.state["services"].setdefault(dep["service"], {"running": True})

    def _deploy(self, did):
        return next((d for d in self.state["deploys"] if d["id"] == did), None)

    def check(self, c):
        s, k = self.state, c["check"]
        if k == "service_exists":
            return c["service"] in s["services"]
        if k == "service_running":
            return s["services"].get(c["service"], {}).get("running", False)
        if k == "deploy_exists":
            return self._deploy(c["deploy_id"]) is not None
        if k == "deploy_is_latest_for_service":
            d = self._deploy(c["deploy_id"])
            return bool(d) and not d.get("reverted") and max(
                (x for x in s["deploys"] if x["service"] == d["service"] and not x.get("reverted")), key=lambda x: x["at"])["id"] == d["id"]
        if k == "deploy_kind_in":
            d = self._deploy(c["deploy_id"])
            return bool(d) and d["kind"] in c["kinds"]
        if k == "key_exists":
            return c["key_alias"] in s["keys"]
        if k == "rpm_at_most_4x_current":
            return int(c["rpm"]) <= 4 * s["keys"].get(c["key_alias"], {"rpm": 0})["rpm"]
        if k == "alias_exists":
            return c["alias"] in s["aliases"]
        raise ValueError(f"unknown precondition {k}")

    def act(self, step, snapshot):
        a, s = step["action"], self.state
        if a in self.fail_on:
            raise RuntimeError(f"simulated failure in {a}")
        if a == "restart":
            s["services"][step["service"]]["running"] = True
        elif a == "stop":
            s["services"][step["service"]]["running"] = False
        elif a == "start":
            s["services"][step["service"]]["running"] = True
        elif a == "revert_deploy":
            self._deploy(step["deploy_id"])["reverted"] = True
        elif a == "reapply_deploy":
            self._deploy(step["deploy_id"]).pop("reverted", None)
        elif a == "set_config":
            s["config"].setdefault(step["service"], {})[step["key"]] = step["value"]
        elif a == "restore_config":
            s["config"][step["service"]] = dict(snapshot["config"].get(step["service"], {}))
        elif a == "set_key_rpm":
            s["keys"][step["key_alias"]]["rpm"] = int(step["rpm"])
        elif a == "restore_key_rpm":
            s["keys"][step["key_alias"]] = dict(snapshot["keys"][step["key_alias"]])
        elif a == "set_alias":
            s["aliases"][step["alias"]] = step["target"]
        elif a == "restore_alias":
            s["aliases"][step["alias"]] = snapshot["aliases"][step["alias"]]
        else:
            raise ValueError(f"unknown action {a}")
