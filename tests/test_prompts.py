from verity import prompts


def test_prompt_passes_lint():
    assert prompts.lint() == []


def test_system_prompt_is_static_so_it_caches():
    a, b = prompts._build.__wrapped__("assessor", "few_shot"), prompts._build.__wrapped__("assessor", "few_shot")
    assert a.text == b.text and a.sha == b.sha  # byte-identical prefix on every run


def test_zero_shot_drops_only_the_examples():
    few, zero = prompts.system_prompt(mode="few_shot"), prompts.system_prompt(mode="zero_shot")
    assert "# Examples" in few.text and "# Examples" not in zero.text
    assert set(few.sections) - set(zero.sections) == {"06_examples.md"}
