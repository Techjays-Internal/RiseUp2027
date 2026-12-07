"""Orchestrator follow-up (DECISIONS.md M04-D16): Claude Code's Bash endpoint is loop-checked."""

from telltale_server.ingest.hooks import claude_code_endpoint


def test_bash_endpoint_profile_includes_loop_detector() -> None:
    bash = claude_code_endpoint("Bash")
    assert bash.kind == "shell"
    assert bash.sensor_profile == [
        "destructive_command",
        "secret_leak",
        "loop_detector",
        "prompt_injection",
    ]


def test_other_tools_keep_default_profiles() -> None:
    edit = claude_code_endpoint("Edit").sensor_profile
    assert "loop_detector" not in edit and "prompt_injection" not in edit


def test_web_fetch_results_are_injection_checked() -> None:
    assert "prompt_injection" in claude_code_endpoint("WebFetch").sensor_profile
