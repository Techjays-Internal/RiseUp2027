from pathlib import Path

POLICY_TEXT = Path(__file__).with_name("policy.md").read_text()
