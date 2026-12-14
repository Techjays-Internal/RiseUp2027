import re
from pathlib import Path

import pytest

import common
import train

MAC = "        5181234567  peak memory footprint\n"
LINUX = "\tMaximum resident set size (kbytes): 2048000\n"


def test_peak_memory_parsing_mac_and_linux():
    assert train.peak_memory_gb("iter 10\n" + MAC) == 5.18
    assert train.peak_memory_gb(LINUX) == pytest.approx(2.1, abs=0.01)
    assert train.peak_memory_gb("no timing output") is None


@pytest.mark.parametrize(("system", "flag"), [("Darwin", "-l"), ("Linux", "-v")])
def test_time_command_per_platform(monkeypatch, system, flag):
    monkeypatch.setattr(train.platform, "system", lambda: system)
    monkeypatch.setattr(train.os.path, "exists", lambda p: True)
    assert train.time_command() == ["/usr/bin/time", flag]
    monkeypatch.setattr(train.os.path, "exists", lambda p: False)
    assert train.time_command() == []


def test_base_models_are_pinned_to_commits():
    for m in train.MODELS.values():
        assert re.fullmatch(r"[0-9a-f]{40}", m["revision"])


def test_recorded_config_has_no_absolute_paths(tmp_path):
    cfg = train.config("qwen2.5-1.5b", common.ROOT / "work" / "data" / "x", common.ROOT / "work" / "adapters" / "x",
                       train.FULL, model_path=tmp_path / "snapshot")
    p = train.portable_config(cfg, "qwen2.5-1.5b")
    assert p["data"] == "llmops/work/data/x" and p["adapter_path"] == "llmops/work/adapters/x"
    assert p["model"] == f"Qwen/Qwen2.5-1.5B-Instruct@{train.MODELS['qwen2.5-1.5b']['revision']}"


def test_rel_never_returns_an_absolute_path():
    assert common.rel(common.RESULTS / "x.json") == "llmops/results/x.json"
    assert common.rel(Path.home() / ".cache" / "x") == "~/.cache/x"
    assert not common.rel("/definitely/elsewhere/file.txt").startswith("/")
