from pathlib import Path

POLICY_TEXT = Path(__file__).with_name("policy.md").read_text()


def policy_section(title: str) -> str:
    """The `## title` section of the policy, heading included."""
    for part in POLICY_TEXT.split("\n## ")[1:]:
        if part.split("\n", 1)[0].strip() == title:
            return "## " + part.rstrip("\n")
    raise KeyError(title)
