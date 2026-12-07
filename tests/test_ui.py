import http.client
import json
import pathlib
import tempfile
import threading
import time

import pytest

from agent.store import LogFileError, open_logs
from agent.webui.server import create_server, describe_event
from evals.fake_model import pai_function_model

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEMO = ROOT / "demo" / "sample_logs.parquet"


@pytest.fixture()
def server():
    srv = create_server(port=0, model=pai_function_model(), trace_dir=pathlib.Path(tempfile.mkdtemp()))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()


def call(srv, method, path, body=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1])
    h = {"Content-Type": "application/json", **(headers or {})}
    c.request(method, path, json.dumps(body) if body is not None else None, h)
    r = c.getresponse()
    return r.status, json.loads(r.read() or b"{}")


def finish(srv, job):
    for _ in range(100):
        _, p = call(srv, "GET", f"/api/jobs/{job}")
        if p["status"] != "running":
            return p
        time.sleep(0.1)
    raise AssertionError("job did not finish")


def test_connect_ask_and_report(server):
    code, s = call(server, "POST", "/api/connect", {"path": str(DEMO)})
    assert code == 200 and s["rows"] > 10000 and len(s["hourly"]) == 72
    code, a = call(server, "POST", "/api/ask", {"message": "check between Jul 16 14:00 and Jul 16 15:30"})
    assert code == 200 and a["window"]["rows"] > 0
    p = finish(server, a["job"])
    assert p["status"] == "done" and p["report"]["verdict"] == "attack"
    ips = {ip for c in p["report"]["campaigns"] for ip in c["source_ips"]}
    key = json.loads((ROOT / "demo" / "answer.json").read_text())
    assert set(key["campaigns"][0]["attacker_ips"]) <= ips
    assert any(e["kind"] == "tool" for e in p["events"]) or p["next"] >= 0


def test_relative_window_is_anchored_to_the_data_end(server):
    call(server, "POST", "/api/connect", {"path": str(DEMO)})
    _, a = call(server, "POST", "/api/ask", {"message": "how is my last 6 hours looking?"})
    assert a["window"]["end"].startswith("2020-07-18T23:") and a["window"]["start"].startswith("2020-07-18T17:")
    finish(server, a["job"])


def test_errors_are_plain_messages_not_crashes(server):
    assert call(server, "POST", "/api/ask", {"message": "hi"})[1]["error"].startswith("connect a log file")
    assert "not found" in call(server, "POST", "/api/connect", {"path": "/no/such/file.parquet"})[1]["error"]
    bad = pathlib.Path(tempfile.mkdtemp()) / "x.txt"
    bad.write_text("nope")
    assert "unsupported" in call(server, "POST", "/api/connect", {"path": str(bad)})[1]["error"]
    call(server, "POST", "/api/connect", {"path": str(DEMO)})
    _, r = call(server, "POST", "/api/ask", {"message": "between Jul 25 and Jul 26"})
    assert "no data" in r["clarify"]


def test_foreign_host_and_non_json_posts_are_refused(server):
    assert call(server, "GET", "/api/state", headers={"Host": "evil.example.com"})[0] == 403
    assert call(server, "POST", "/api/connect", {"path": "x"}, headers={"Content-Type": "text/plain"})[0] == 415


def test_csv_with_other_column_names_and_empty_window(server):
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "access.csv").write_text(
        "timestamp,ip,method,url,status_code\n"
        "2020-07-18T10:00:00Z,1.2.3.4,GET,/,200\n2020-07-18T14:00:00Z,1.2.3.5,GET,/a,404\n")
    code, s = call(server, "POST", "/api/connect", {"path": str(d)})  # a folder works too
    assert code == 200 and s["rows"] == 2 and s["mapped"]["src_ip"] == "ip" and "user_agent" in s["missing_optional"]
    _, a = call(server, "POST", "/api/ask", {"message": "between Jul 18 11:00 and Jul 18 12:00"})
    p = finish(server, a["job"])
    assert p["status"] == "done" and p["report"]["verdict"] == "unclear" and p["run"]["cost_usd"] == 0.0


def test_missing_required_columns_say_which():
    d = pathlib.Path(tempfile.mkdtemp()) / "x.csv"
    d.write_text("timestamp,foo\n2020-07-18T10:00:00Z,1\n")
    with pytest.raises(LogFileError, match="missing required column"):
        open_logs(d)


def test_progress_lines_are_plain_english_and_html_is_not_interpreted():
    ev = {"type": "tool_call", "tool": "query_logs", "arguments": json.dumps({"ip": "<img src=x>"}), "error": False}
    assert describe_event(ev)["text"] == "Looking at requests: ip <img src=x>"  # sent as text; the page uses textContent
    assert "textContent" in (ROOT / "agent/webui/index.html").read_text()
    assert "innerHTML" not in (ROOT / "agent/webui/index.html").read_text()


def test_wrong_file_error_names_few_columns_and_folder_is_capped():
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "other.csv").write_text(",".join(f"col{i}" for i in range(30)) + "\n" + ",".join("x" * 30) + "\n")
    with pytest.raises(LogFileError) as e:
        open_logs(d)
    assert "col4" in str(e.value) and "col5" not in str(e.value)
    for i in range(201):
        (d / f"f{i}.csv").write_text("a\n1\n")
    with pytest.raises(LogFileError, match="at most 200"):
        open_logs(d)
