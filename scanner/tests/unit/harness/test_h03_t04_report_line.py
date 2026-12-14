"""H03-T04: the caps (from config) and the run's use of them are shown in the scan output."""

from __future__ import annotations

from telltale_scanner.cli import confirmation, harness_line
from telltale_scanner.harness.confirm import AutoConfirm, Refuse


def test_H03_T04_extra_scan_output_shows_caps_and_stop() -> None:
    h = {
        "guard": {"steps": 15, "caps": {"max_steps": 60, "max_cost_usd": 1.0}},
        "costs": {"cost_usd": 0.0123, "llm_calls": 4, "retries": 1, "repairs": 0, "wall_s": 9.5},
        "confirmation": "--yes",
        "stop_reason": None,
    }
    line = harness_line(h)
    assert line == (
        "harness: steps 15/60 | cost $0.012/$1.00 | llm calls 4 (retries 1, repairs 0) | 9.5s"
        " | write: --yes"
    )
    h["stop_reason"] = "cost cap reached: …"
    assert harness_line(h).endswith("STOPPED: cost cap reached: …")
    assert harness_line({}) is None


def test_H03_T04_extra_cli_confirmation_modes() -> None:
    assert confirmation(True) == AutoConfirm("--yes")
    refuse = confirmation(False, interactive=False)
    assert isinstance(refuse, Refuse) and "--yes" in refuse.message
    assert callable(confirmation(False, interactive=True))
