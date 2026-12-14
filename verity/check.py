"""`verity check [--live]`: is this machine ready to run an assessment? One line per item, with the fix if it fails."""
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from verity import prompts
from verity.sources.passive import NoRedirect

ROOT = Path(__file__).resolve().parent.parent


def _base() -> str:
    return os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1").rstrip("/")


def _shown() -> str:
    """The endpoint for printing: scheme, host and port only. A username, password, path or query could hold a key."""
    u = urlsplit(_base())
    host = (u.hostname or "?") + (f":{u.port}" if u.port else "")
    return urlunsplit((u.scheme, host, "", "", ""))


def _endpoint() -> tuple[bool, str]:
    if urlsplit(_base()).scheme not in ("http", "https"):  # urlopen would also read file:// paths
        return False, "OPENAI_BASE_URL must be an http:// or https:// URL"
    try:
        urllib.request.build_opener(NoRedirect).open(_base() + "/models", timeout=5)
        return True, f"model endpoint reachable at {_shown()}"
    except urllib.error.HTTPError:
        return True, f"model endpoint answers at {_shown()}"  # a 401/404/redirect still means something listens
    except Exception as e:
        return False, (f"model endpoint not reachable at {_shown()} ({type(e).__name__}). Start subAPI "
                       "(`cd subAPI && npm start`) or set OPENAI_BASE_URL in .env")


def _one_call() -> tuple[bool, str]:
    from verity.agent.llm import OpenAICompatModel
    try:
        r = OpenAICompatModel().complete([{"role": "user", "content": "Reply with the single word: ok"}], [])
        return True, f"one model call worked ({r.model}, {r.latency_ms} ms, {r.prompt_tokens}+{r.completion_tokens} tokens)"
    except Exception as e:
        code = getattr(e, "status_code", None)  # the class and HTTP status only: error text can echo a key
        return False, (f"model call failed: {type(e).__name__}" + (f" (HTTP {code})" if code else "")
                       + ". Check VERITY_MODEL and the gateway log")


def run_checks(live: bool = False, root: Path = ROOT) -> list[tuple[bool, str]]:
    out: list[tuple[bool, str]] = []
    ok = sys.version_info >= (3, 12)
    out.append((ok, f"python {sys.version_info.major}.{sys.version_info.minor}" + ("" if ok else " (need 3.12+; run `uv sync`)")))
    out.append(((root / ".env").exists(), ".env present" if (root / ".env").exists()
                else ".env missing: run `cp .env.example .env`"))
    problems = prompts.lint()
    out.append((not problems, "prompt lint OK" if not problems else f"prompt lint: {problems[0]}"))
    cases = sorted((root / "evals" / "cases").glob("*/case.json"))
    out.append((len(cases) > 0, f"{len(cases)} eval cases found" if cases
                else "no eval cases: run `uv run python -m evals.build_cases`"))
    try:
        import ddgs  # noqa: F401
        out.append((True, "web search library (ddgs) installed, no key needed"))
    except ImportError:
        out.append((False, "ddgs missing: run `uv sync`"))
    out.append(_endpoint())
    if live and out[-1][0]:
        out.append(_one_call())
    elif live:
        out.append((False, "skipped the model call: the endpoint is not reachable"))
    return out


def main(live: bool = False) -> int:
    results = run_checks(live)
    for ok, text in results:
        print(("✓ " if ok else "✗ ") + text)
    if not live:
        print("(add --live to make one real model call)")
    return 0 if all(ok for ok, _ in results) else 1
