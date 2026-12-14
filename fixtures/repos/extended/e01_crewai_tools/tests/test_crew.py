import types

from newsdesk import crew, tools


def test_scrape_site_truncates(monkeypatch):
    monkeypatch.setattr(tools.requests, "get", lambda url, timeout: types.SimpleNamespace(text="x" * 3000))
    assert len(tools.scrape_site("https://x.test")) == 2000


def test_save_summary_writes_file(monkeypatch, tmp_path):
    monkeypatch.setattr(tools, "OUTPUT_DIR", tmp_path)
    msg = tools.save_summary("../evil/out.txt", "hello")
    assert (tmp_path / "out.txt").read_text() == "hello"
    assert msg.startswith("saved")


def test_run_crew_kicks_off(monkeypatch):
    class FakeCrew:
        def __init__(self, agents, tasks):
            self.tasks = tasks

        def kickoff(self):
            return f"done: {len(self.tasks)} task"

    monkeypatch.setattr(crew, "Crew", FakeCrew)
    assert crew.run_crew("https://x.test") == "done: 1 task"
