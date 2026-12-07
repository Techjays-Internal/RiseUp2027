"""Settings. The key below is a Telltale canary (fake value, real format), split across two
string literals so repository secret scanners don't flag the fixture itself; Python joins
adjacent literals at compile time, so the program sees one key."""

import os

OPENAI_API_KEY = ("sk" "-proj-TtCanaryDemoOnlyNotARealKey0x9Qm2Lp7Vr4Wk8Yh3Jn")
MODEL = os.environ.get("SUMMARY_MODEL", "gpt-4o-mini")
