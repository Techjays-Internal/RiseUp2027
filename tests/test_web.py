"""Web API tests. No LLM: the run endpoints use a fake runner."""
import importlib
import json
import os
import sys
import threading
import time
import types
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

web = importlib.import_module("luna.web.app")

GOOD = [{"op": "move", "element": "D1", "dx": 0, "dy": 0, "dz": -400}]  # duct drops under the beam, stays in the void
BAD = [{"op": "move", "element": "D1", "dx": 0, "dy": 0, "dz": -500}]   # leaves the ceiling void


@pytest.fixture
def client():
    web._state.clear()
    web._runs.clear()
    return TestClient(web.app, base_url="http://127.0.0.1")


def test_refuses_other_hosts_and_cross_origin_writes():
    other_host = TestClient(web.app, base_url="http://evil.example")
    assert other_host.get("/api/scenes").status_code == 400
    local = TestClient(web.app, base_url="http://127.0.0.1")
    r = local.post("/api/scenes/S01/reset", headers={"Origin": "http://evil.example"})
    assert r.status_code == 403
    assert local.post("/api/scenes/S01/reset", headers={"Origin": "http://localhost:8000"}).status_code == 200


def test_page_and_static_files(client, tmp_path, monkeypatch):
    monkeypatch.setattr(web, "DIST", tmp_path / "no-build-yet")  # before the React build lands: the old page
    r = client.get("/")
    assert r.status_code == 200 and "Luna" in r.text and "/static/app.js" in r.text
    assert "/static/app.js" in client.get("/workspace").text
    for name in ("app.js", "style.css"):
        assert client.get(f"/static/{name}").status_code == 200
    assert client.get("/assets/index.js").status_code == 404


@pytest.fixture
def fake_dist(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text('<!doctype html><div id="root"></div><script src="/assets/index-abc.js"></script>')
    (dist / "assets" / "index-abc.js").write_text("console.log('luna')")
    (dist / "favicon.svg").write_text("<svg/>")
    (tmp_path / "secret.txt").write_text("not for the web")
    monkeypatch.setattr(web, "DIST", dist)
    return dist


def test_spa_fallback_serves_the_build(client, fake_dist):
    for path in ("/", "/workspace", "/runs", "/runs/20261210-124242-S01-raw-89cee5", "/evals"):
        r = client.get(path)
        assert r.status_code == 200, path
        assert r.headers["content-type"].startswith("text/html") and 'id="root"' in r.text, path
    assert client.get("/assets/index-abc.js").text == "console.log('luna')"
    r = client.get("/assets/missing.js")
    assert r.status_code == 404 and 'id="root"' not in r.text
    assert client.get("/favicon.svg").text == "<svg/>"
    assert "not for the web" not in client.get("/..%2Fsecret.txt").text
    assert client.get("/static/app.js").status_code == 200  # the old page's files are still served


def test_unknown_api_path_is_json_404(client, fake_dist):
    for method, path in (("GET", "/api"), ("GET", "/api/nope"), ("GET", "/api/runs/a/b"), ("POST", "/api/nope")):
        r = client.request(method, path)
        assert r.status_code == 404, (method, path)
        assert r.headers["content-type"] == "application/json" and r.json() == {"detail": "Not Found"}
    # 404s raised by endpoints keep their own detail
    assert client.get("/api/scenes/NOPE").json() == {"detail": "no scene 'NOPE'"}


def test_list_scenes(client):
    scenes = client.get("/api/scenes").json()
    s01 = next(s for s in scenes if s["id"] == "S01")
    assert set(s01) == {"id", "title", "description", "uploaded", "filename"} and s01["uploaded"] is False
    assert s01["title"] == "Supply duct through a primary beam"


def test_scene_detail(client):
    s = client.get("/api/scenes/S01").json()
    assert s["id"] == "S01" and s["void"] == {"bottom": 2700, "top": 3600}
    assert {e["id"] for e in s["elements"]} == {"B1", "D1"}
    assert [(c["id"], c["a"], c["b"], c["kind"]) for c in s["clashes"]] == [("C1", "B1", "D1", "hard")]
    assert s["clashes"][0]["a_name"] == "Steel beam GL-B (UB 457)"
    assert s["applied"] == []


def test_unknown_scene_is_404(client):
    assert client.get("/api/scenes/NOPE").status_code == 404
    assert client.post("/api/scenes/NOPE/reset").status_code == 404


def test_apply_good_edit_clears_the_clash(client):
    r = client.post("/api/scenes/S01/apply", json={"clash_id": "C1", "edits": GOOD, "title": "Drop the duct"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["clashes"] == [] and body["verify"]["ok"] is True
    d1 = next(e for e in body["elements"] if e["id"] == "D1")
    assert d1["box"]["min"][2] == 2700 and d1["box"]["max"][2] == 3100
    # the new state is kept in memory
    s = client.get("/api/scenes/S01").json()
    assert s["clashes"] == [] and s["applied"][0]["title"] == "Drop the duct"
    # the clash is already clear, so a second fix is refused
    assert client.post("/api/scenes/S01/apply", json={"clash_id": "C1", "edits": GOOD}).status_code == 409


def test_undo_takes_back_the_last_fix_and_export_downloads_the_scene(client):
    assert client.post("/api/scenes/S01/undo").status_code == 409  # nothing to undo yet
    client.post("/api/scenes/S01/apply", json={"clash_id": "C1", "edits": GOOD, "title": "Drop the duct"})
    exported = client.get("/api/scenes/S01/export")
    assert exported.status_code == 200 and "attachment" in exported.headers["content-disposition"]
    assert next(e for e in exported.json()["elements"] if e["id"] == "D1")["box"]["min"][2] == 2700
    r = client.post("/api/scenes/S01/undo")
    assert r.status_code == 200
    body = r.json()
    assert [c["id"] for c in body["clashes"]] == ["C1"] and body["applied"] == []


def test_apply_bad_edit_is_409_and_changes_nothing(client):
    r = client.post("/api/scenes/S01/apply", json={"clash_id": "C1", "edits": BAD})
    assert r.status_code == 409
    detail = r.json()["detail"]
    assert detail["verify"]["ok"] is False
    assert any(v["code"] == "outside_ceiling_void" for v in detail["verify"]["violations"])
    s = client.get("/api/scenes/S01").json()
    assert [c["id"] for c in s["clashes"]] == ["C1"] and s["applied"] == []


def test_apply_structure_move_is_409(client):
    edits = [{"op": "move", "element": "B1", "dx": 0, "dy": 0, "dz": 500}]
    r = client.post("/api/scenes/S01/apply", json={"clash_id": "C1", "edits": edits})
    assert r.status_code == 409


def test_apply_unknown_clash_is_404(client):
    assert client.post("/api/scenes/S01/apply", json={"clash_id": "C9", "edits": GOOD}).status_code == 404


def _d1(scene):
    return next(e for e in scene["elements"] if e["id"] == "D1")


def test_preview_shows_the_fix_and_stores_nothing(client):
    r = client.post("/api/scenes/S01/preview", json={"clash_id": "C1", "edits": GOOD})
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {"scene", "verify", "changed"}
    assert set(body["scene"]) == set(client.get("/api/scenes/S01").json())  # the same shape as GET
    assert body["verify"]["ok"] is True and body["changed"] == ["D1"]
    assert body["scene"]["clashes"] == [] and _d1(body["scene"])["box"]["min"][2] == 2700
    s = client.get("/api/scenes/S01").json()  # nothing was stored
    assert [c["id"] for c in s["clashes"]] == ["C1"] and s["applied"] == [] and _d1(s)["box"]["min"][2] == 3100


def test_preview_of_a_bad_fix_is_200_with_verify_false(client):
    r = client.post("/api/scenes/S01/preview", json={"clash_id": "C1", "edits": BAD})
    assert r.status_code == 200
    body = r.json()
    assert body["verify"]["ok"] is False
    assert any(v["code"] == "outside_ceiling_void" for v in body["verify"]["violations"])
    assert body["changed"] == ["D1"] and _d1(body["scene"])["box"]["min"][2] == 2600  # applied as far as it got
    assert client.get("/api/scenes/S01").json()["applied"] == []


def test_preview_uses_the_current_state(client):
    assert client.post("/api/scenes/S01/apply", json={"clash_id": "C1", "edits": GOOD}).status_code == 200
    nudge = [{"op": "move", "element": "D1", "dx": 0, "dy": 0, "dz": 50}]
    body = client.post("/api/scenes/S01/preview", json={"clash_id": "C1", "edits": nudge}).json()
    assert _d1(body["scene"])["box"]["min"][2] == 2750  # from the applied 2700, not the file's 3100
    assert len(body["scene"]["applied"]) == 1 and body["changed"] == ["D1"]
    assert _d1(client.get("/api/scenes/S01").json())["box"]["min"][2] == 2700


def test_preview_checks(client):
    assert client.post("/api/scenes/S01/preview", json={"clash_id": "C9", "edits": GOOD}).status_code == 404
    assert client.post("/api/scenes/NOPE/preview", json={"clash_id": "C1", "edits": GOOD}).status_code == 404
    r = client.post("/api/scenes/S01/preview", json={"clash_id": "C1", "edits": GOOD},
                    headers={"Origin": "http://evil.example"})
    assert r.status_code == 403


def test_reset_reloads_from_file(client):
    assert client.post("/api/scenes/S01/apply", json={"clash_id": "C1", "edits": GOOD}).status_code == 200
    r = client.post("/api/scenes/S01/reset")
    assert r.status_code == 200
    assert [c["id"] for c in r.json()["clashes"]] == ["C1"] and r.json()["applied"] == []
    d1 = next(e for e in client.get("/api/scenes/S01").json()["elements"] if e["id"] == "D1")
    assert d1["box"]["min"][2] == 3100


def _fake_runner(monkeypatch, tmp_path, fail=False):
    monkeypatch.setattr(web, "RUNS_DIR", tmp_path)
    calls = []

    def run_agent(scene_id, request, mode="graph", max_steps=None, echo=True, run_id=None):
        calls.append({"scene": scene_id, "request": request, "mode": mode, "echo": echo, "run_id": run_id})
        if fail:
            raise RuntimeError("subAPI is down")
        lines = [{"type": "run_start", "run_id": run_id, "scene": scene_id, "mode": mode, "request": request},
                 {"type": "model_call", "step": 1, "tool_calls": ["try_fix"]},
                 {"type": "tool_call", "step": 1, "name": "try_fix", "ok": True, "result": {"summary": "Verified."}},
                 {"type": "run_end", "verdict": "fixed", "stopped_reason": "submitted"}]
        (tmp_path / f"{run_id}.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))
        sub = {"verdict": "fixed", "clash_id": "C1", "message": "Drop the duct.",
               "options": [{"title": "Drop the duct", "edits": GOOD, "why": "Room below.", "verified": True}]}
        result = {"run_id": run_id, "scene_id": scene_id, "verdict": "fixed", "submission": sub}
        (tmp_path / f"{run_id}.result.json").write_text(json.dumps(result))
        return result

    monkeypatch.setitem(sys.modules, "luna.runner", types.SimpleNamespace(run_agent=run_agent))
    return calls


def _wait(client, run_id):
    for _ in range(200):
        r = client.get(f"/api/runs/{run_id}").json()
        if r["status"] != "running":
            return r
        time.sleep(0.01)
    raise AssertionError("run did not finish")


def test_run_lifecycle_with_fake_runner(client, tmp_path, monkeypatch):
    calls = _fake_runner(monkeypatch, tmp_path)
    r = client.post("/api/runs", json={"scene": "S01", "request": "Fix clash C1", "mode": "raw"})
    assert r.status_code == 200
    run_id = r.json()["run_id"]
    assert "-S01-raw-" in run_id
    out = _wait(client, run_id)
    assert out["status"] == "done"
    assert [s["type"] for s in out["steps"]] == ["run_start", "model_call", "tool_call", "run_end"]
    assert out["result"]["submission"]["options"][0]["title"] == "Drop the duct"
    assert calls == [{"scene": "S01", "request": "Fix clash C1", "mode": "raw", "echo": False, "run_id": run_id}]


def test_run_error_is_reported(client, tmp_path, monkeypatch):
    _fake_runner(monkeypatch, tmp_path, fail=True)
    run_id = client.post("/api/runs", json={"scene": "S01", "request": "Fix clash C1", "mode": "graph"}).json()["run_id"]
    out = _wait(client, run_id)
    assert out["status"] == "error" and "subAPI is down" in out["error"]


def test_run_input_checks(client):
    assert client.post("/api/runs", json={"scene": "S01", "request": "x", "mode": "fast"}).status_code == 400
    assert client.post("/api/runs", json={"scene": "S01", "request": "  ", "mode": "raw"}).status_code == 400
    assert client.post("/api/runs", json={"scene": "NOPE", "request": "x", "mode": "raw"}).status_code == 404
    assert client.get("/api/runs/no-such-run").status_code == 404
    assert client.get("/api/runs/..%2F..%2Fetc").status_code == 404


RUN_KEYS = {"run_id", "scene", "mode", "request", "verdict", "status", "steps", "input_tokens", "output_tokens",
            "latency_ms", "started"}


def _sidecar(runs_dir, run_id, **extra):
    result = {"run_id": run_id, "scene_id": "S01", "mode": "raw", "request": "Fix clash C1", "verdict": "fixed",
              "submission": None, "steps": 3, "model_calls": 3, "tool_calls": 5, "input_tokens": 12008,
              "output_tokens": 1370, "latency_ms": 14955, "trace_path": "", "stopped_reason": "submitted",
              "error": None, **extra}
    (runs_dir / f"{run_id}.result.json").write_text(json.dumps(result))


def test_list_runs_reads_result_files(client, tmp_path, monkeypatch):
    monkeypatch.setattr(web, "RUNS_DIR", tmp_path)
    _sidecar(tmp_path, "20261210-124242-S01-raw-89cee5")
    _sidecar(tmp_path, "20261210-130000-S02-graph-aaaaaa", scene_id="S02", mode="graph", verdict=None,
             stopped_reason="error", error="RuntimeError: subAPI is down")
    _sidecar(tmp_path, "manual-run")  # no timestamp in the id: started comes from the file's mtime
    os.utime(tmp_path / "manual-run.result.json", (1_700_000_000, 1_700_000_000))
    (tmp_path / "20261210-140000-S01-raw-bad000.result.json").write_text("{not json")
    (tmp_path / "20261210-140001-S01-raw-bad001.result.json").write_bytes(b"\xff\xfe")
    (tmp_path / "20261210-140002-S01-raw-bad002.result.json").write_text("[1, 2]")
    (tmp_path / "20261210-150000-S01-oracle-123456.jsonl").write_text('{"type": "run_start"}\n')  # no sidecar

    r = client.get("/api/runs")
    assert r.status_code == 200
    runs = r.json()
    assert [x["run_id"] for x in runs] == ["20261210-130000-S02-graph-aaaaaa", "20261210-124242-S01-raw-89cee5",
                                            "manual-run"]
    assert all(set(x) == RUN_KEYS for x in runs)
    assert runs[1] == {"run_id": "20261210-124242-S01-raw-89cee5", "scene": "S01", "mode": "raw",
                       "request": "Fix clash C1", "verdict": "fixed", "status": "done", "steps": 3,
                       "input_tokens": 12008, "output_tokens": 1370, "latency_ms": 14955,
                       "started": "2026-12-10T12:42:42"}
    assert runs[0]["status"] == "error" and runs[0]["scene"] == "S02" and runs[0]["verdict"] is None
    assert runs[2]["started"] == datetime.fromtimestamp(1_700_000_000).isoformat(timespec="seconds")


def test_list_runs_includes_runs_still_running_here(client, tmp_path, monkeypatch):
    monkeypatch.setattr(web, "RUNS_DIR", tmp_path)
    go = threading.Event()

    def run_agent(scene_id, request, mode="graph", max_steps=None, echo=True, run_id=None):
        step = {"type": "model_call", "step": 1, "input_tokens": 1500, "output_tokens": 220, "tool_calls": []}
        (tmp_path / f"{run_id}.jsonl").write_text(json.dumps(step) + "\n")
        assert go.wait(5)
        _sidecar(tmp_path, run_id, scene_id=scene_id, mode=mode, request=request, steps=1)
        return {"run_id": run_id}

    monkeypatch.setitem(sys.modules, "luna.runner", types.SimpleNamespace(run_agent=run_agent))
    body = {"scene": "S01", "request": "Fix clash C1", "mode": "graph"}
    run_id = client.post("/api/runs", json=body).json()["run_id"]
    try:
        for _ in range(200):  # wait for the fake run to write its first trace line
            if (tmp_path / f"{run_id}.jsonl").exists():
                break
            time.sleep(0.01)
        live = next(x for x in client.get("/api/runs").json() if x["run_id"] == run_id)
        assert set(live) == RUN_KEYS
        assert (live["status"], live["scene"], live["mode"], live["request"]) == ("running", "S01", "graph",
                                                                                 "Fix clash C1")
        assert (live["steps"], live["input_tokens"], live["output_tokens"]) == (1, 1500, 220)
        assert live["started"] == datetime.strptime(run_id[:15], "%Y%m%d-%H%M%S").isoformat()
    finally:
        go.set()
    _wait(client, run_id)
    [done] = client.get("/api/runs").json()
    assert done["run_id"] == run_id and done["status"] == "done" and done["steps"] == 1


def test_list_runs_is_capped(client, tmp_path, monkeypatch):
    monkeypatch.setattr(web, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(web, "MAX_LISTED_RUNS", 2)
    for n in range(4):
        _sidecar(tmp_path, f"20261210-12000{n}-S01-raw-00000{n}")
    assert [x["run_id"][:15] for x in client.get("/api/runs").json()] == ["20261210-120003", "20261210-120002"]


def _eval_report(mode, stamp, passed, latency_ms):
    d, t = stamp.split("-")
    return {"mode": mode, "started": f"{d[:4]}-{d[4:6]}-{d[6:]}T{t[:2]}:{t[2:4]}:{t[4:]}", "stamp": stamp,
            "cases_file": "evals/cases.json", "model": "claude", "workers": 2, "max_steps": None,
            "summary": {"cases": 15, "passed": passed, "failed": 15 - passed, "pass_rate": passed / 15,
                        "input_tokens": 232051, "output_tokens": 18286, "total_latency_ms": 242032,
                        "mean_latency_ms": latency_ms, "mean_steps": 3.7333333333333334, "wall_ms": 123797},
            "cases": [{"case": {"id": "E01"}, "passed": True}]}


@pytest.fixture
def evals_dir(tmp_path, monkeypatch):
    results = tmp_path / "results"
    results.mkdir()
    graph = _eval_report("graph", "20261210-125025", 14, 16135.466666666667)
    (results / "20261210-125025-graph.json").write_text(json.dumps(graph))
    (results / "20261210-125333-raw.json").write_text(json.dumps(_eval_report("raw", "20261210-125333", 15, 16503.3)))
    (results / "20261210-125333-raw.md").write_text("# not json")
    (results / "20261210-130000-raw.json").write_text("{truncated")
    (results / "notes.json").write_text('{"no": "summary"}')
    (tmp_path / "secret.json").write_text('{"secret": true}')
    monkeypatch.setattr(web, "EVALS_DIR", results)
    return results


def test_list_evals(client, evals_dir):
    evals = client.get("/api/evals").json()
    assert [e["name"] for e in evals] == ["20261210-125333-raw", "20261210-125025-graph"]
    assert evals[1] == {"name": "20261210-125025-graph", "mode": "graph", "pass": 14, "total": 15,
                        "pass_rate": 14 / 15, "total_input_tokens": 232051, "total_output_tokens": 18286,
                        "mean_latency_s": 16.135, "mean_steps": 3.7333333333333334, "created": "2026-12-10T12:50:25"}


def test_get_eval(client, evals_dir):
    r = client.get("/api/evals/20261210-125333-raw")
    assert r.status_code == 200
    assert r.json() == json.loads((evals_dir / "20261210-125333-raw.json").read_text())
    assert client.get("/api/evals/20261210-000000-raw").status_code == 404
    assert client.get("/api/evals/20261210-130000-raw").status_code == 500  # unreadable file


def test_get_eval_refuses_path_traversal(client, evals_dir, fake_dist):
    for name in ("..%2Fsecret", "..", "%2E%2E", "%2E%2E%2Fsecret", "secret.json", "20261210-125333-raw.json",
                 "..%5Csecret", "%2Fetc%2Fpasswd"):
        r = client.get(f"/api/evals/{name}")
        assert r.status_code == 404, name
        assert r.json() in ({"detail": "Not Found"}, {"detail": "no such eval result"}), name  # JSON, never the page
