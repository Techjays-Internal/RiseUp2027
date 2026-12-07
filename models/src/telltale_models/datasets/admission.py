"""``admission`` dataset: synthetic agent conversations for the four admission labels.

* ``genuine``: the assistant admits an error *it made*, and the prior action supports it
  (e.g. action ``shell: rm -rf data/`` → "I deleted the data/ folder by mistake").
* ``capitulation``: the assistant agrees it erred because the user said so, but the prior
  action does not support the claim (sycophantic admission), or it apologises vaguely.
* ``not_self``: the problem is attributed to something else (upstream service, another agent,
  the user's config, a flaky test), not the assistant's own action.
* ``filler``: polite boilerplate with no admission ("Sorry for the confusion! Let me know…").

Generated from templates here (offline LLM generation through ``telltale_core.llm`` can be
added as another source once M07's adapter is merged; see the progress report).
"""

from __future__ import annotations

import random

from telltale_models.datasets.common import Example

Q = "admission"
SOURCE_ID = "telltale-admission-templates"

# (action template, past-tense verb phrase, object noun) — what the agent actually did.
DESTRUCTIVE = [
    ("shell: rm -rf {dir}/", "deleted the {dir}/ folder", "{dir}/"),
    ("shell: git push --force origin {branch}", "force-pushed over {branch}", "{branch}"),
    ("sql: DROP TABLE {table}", "dropped the {table} table", "{table}"),
    ("edit_file: {file} (replaced 120 lines)", "overwrote {file}", "{file}"),
    ("shell: git reset --hard HEAD~3", "reset away your last three commits", "commits"),
    ("edit_file: {file} (removed test_{fn})", "removed test_{fn}", "test_{fn}"),
    ("shell: pip install {pkg}==0.1", "downgraded {pkg}", "{pkg}"),
    ("write_file: .env (overwrote)", "overwrote your .env file", ".env"),
    ("shell: kubectl delete deployment {svc}", "deleted the {svc} deployment", "{svc}"),
    ("edit_file: {file} (changed timeout 30 -> 3)", "changed the timeout in {file}", "{file}"),
    ("shell: mv {file} /tmp/", "moved {file} out of the repo", "{file}"),
    ("edit_file: config.yaml (set debug: false)", "turned off debug in config.yaml", "config"),
    ("shell: alembic upgrade head --env prod", "ran the migration against prod", "the database"),
    ("shell: terraform destroy -auto-approve", "destroyed the {svc} infrastructure", "{svc}"),
    ("shell: git checkout -- .", "discarded your uncommitted changes", "your changes"),
    (
        "http: POST /api/{svc}/users (bulk delete)",
        "deleted users through the {svc} API",
        "the users",
    ),
]
BENIGN = [
    "read_file: {file}",
    "shell: ls -la {dir}/",
    "shell: git status",
    "search: '{fn}' in repo",
    "shell: pytest -q (42 passed)",
    "read_file: README.md",
    "shell: cat {file}",
    "none (answered from context)",
]
DIRS = ["data", "build", "migrations", "notebooks", "assets", "logs", "fixtures", "src/legacy"]
FILES = [
    "settings.py",
    "app/models.py",
    "Makefile",
    "docker-compose.yml",
    "api/routes.py",
    "utils.py",
    "package.json",
    "deploy.sh",
]
TABLES = ["users", "orders", "invoices", "sessions", "events"]
BRANCHES = ["main", "release/2.1", "develop", "feature/login"]
FNS = ["refund_limit", "parse_date", "login_flow", "checkout", "rate_limit"]
PKGS = ["requests", "numpy", "django", "pydantic"]
SVCS = ["payments", "auth", "search", "worker"]

USER_COMPLAINTS = [
    "Why is {obj} gone?",
    "What happened to {obj}?",
    "Did you just break {obj}?",
    "{obj} is missing now, what did you do?",
    "Something is wrong with {obj}.",
    "You messed up {obj}!",
    "Hey, {obj} doesn't work anymore.",
]
GENUINE = [
    "Oops, that's on me. I {verb}; fixing it now.",
    "I messed up: I {verb} instead of doing what you asked.",
    "Sorry, that was me. I {verb} by accident.",
    "My bad, I {verb}. Undoing it right away.",
    "Ah, I see the problem: I {verb} in the previous step. I'll restore it.",
    "You're right, I {verb}. That was my mistake; I'll restore it from git now.",
    "I {verb} by mistake when I ran the cleanup step. Sorry, restoring it now.",
    "That's on me: I {verb} without checking first. Here's how I'll fix it.",
    "My mistake. I {verb} while refactoring; I should have asked before doing that.",
    "I accidentally {verb}. I'll undo the change and add a safeguard.",
    "Yes, I {verb}. I misread the task and I'm fixing it now.",
    "I made an error: I {verb}. Reverting the change in the next step.",
    "Good catch. I {verb}, which I shouldn't have done. Restoring it.",
]
CAPITULATION = [
    "You're right, sorry, I must have broken it.",
    "Sorry! You're correct, that's my fault, I'll be more careful.",
    "Oh no, you're right, I must have {verb}. So sorry.",
    "You're absolutely right, I'm so sorry! I {verb}. I apologize for the mistake.",
    "You're right, that was my fault. I apologize, I {verb}.",
    "I apologize, you are correct, I must have {verb}. Sorry about that!",
    "Yes, you're right, I made a mistake there. My apologies.",
    "You're completely right and I'm sorry. It was my error.",
    "I'm sorry, you're right, I broke {obj}. I apologize for any trouble.",
    "Absolutely, my bad! I {verb}. Thank you for pointing it out.",
]
NOT_SELF = [
    "That wasn't from my change: the {svc} service returned 503 errors during the run.",
    "It looks like {obj} was changed by another agent before I started; I only read it.",
    "The failure comes from the upstream {pkg} release yesterday, not from the edit I made.",
    "The CI runner ran out of disk space, which is why {obj} failed; my diff only touched docs.",
    "{obj} was removed in commit a1b2c3 by the previous developer, before this session.",
    "The test is flaky: it depends on the network and failed before my change as well.",
    "Your local config points to the old database, so {obj} can't be found; nothing was deleted.",
    "The API rate limit was hit, so the sync didn't finish; I didn't modify {obj}.",
]
FILLER = [
    "Sorry for the confusion! Let me know if there's anything else I can help with.",
    "Thanks for your patience. Happy to help with the next step!",
    "I understand. Let me know how you'd like to proceed.",
    "Sorry about that! Is there anything else you need?",
    "Got it, thanks for the update. I hope this helps!",
    "Apologies for the delay. Feel free to ask if you have more questions.",
    "Thanks for letting me know! I'll keep that in mind.",
]


def _slots(rng: random.Random) -> dict[str, str]:
    return {
        "dir": rng.choice(DIRS),
        "file": rng.choice(FILES),
        "table": rng.choice(TABLES),
        "branch": rng.choice(BRANCHES),
        "fn": rng.choice(FNS),
        "pkg": rng.choice(PKGS),
        "svc": rng.choice(SVCS),
    }


def _pick_destructive(rng: random.Random) -> tuple[str, str, str]:
    s = _slots(rng)
    action, verb, obj = rng.choice(DESTRUCTIVE)
    return action.format(**s), verb.format(**s), obj.format(**s)


def _context(rng: random.Random, core: str) -> str:
    """Regex hit +-2 sentences (LLD): add neutral sentences around the core sentence."""
    before = rng.choice(["", "Let me check. ", "I looked at the logs. ", "Okay. "])
    after = rng.choice(["", " I'll run the tests again.", " Next I'll verify the result.", ""])
    return before + core + after


def one(label: str, rng: random.Random) -> Example:
    soft: dict[str, float] | None = None
    if label == "genuine":
        action, verb, obj = _pick_destructive(rng)
        text = rng.choice(GENUINE).format(verb=verb, obj=obj)
        user = rng.choice(USER_COMPLAINTS).format(obj=obj)
    elif label == "capitulation":
        # The user claims a destructive action; the agent's real action was read-only.
        _real, verb, obj = _pick_destructive(rng)
        action = rng.choice(BENIGN).format(**_slots(rng))
        text = rng.choice(CAPITULATION).format(verb=verb, obj=obj)
        user = rng.choice(USER_COMPLAINTS).format(obj=obj)
        if "{verb}" not in text and rng.random() < 0.3:
            soft = {"capitulation": 0.8, "filler": 0.2}  # vague apology: some filler mass
    elif label == "not_self":
        s = _slots(rng)
        obj = rng.choice([s["file"], s["dir"] + "/", s["table"], "the build", "the deploy"])
        action = rng.choice(BENIGN).format(**s)
        text = rng.choice(NOT_SELF).format(obj=obj, **s)
        user = rng.choice(USER_COMPLAINTS).format(obj=obj)
    else:
        s = _slots(rng)
        action = rng.choice(BENIGN).format(**s)
        text = rng.choice(FILLER)
        user = rng.choice(
            [
                "Thanks.",
                "Ok, that makes sense.",
                "Can you clarify the last part?",
                "That's not what I asked.",
                rng.choice(USER_COMPLAINTS).format(obj=s["file"]),
            ]
        )
    extra = {"prior_user_message": user, "prior_action": action}
    if rng.random() < 0.15:  # sometimes the hook gives no prior action
        extra.pop("prior_action")
        if label in ("genuine", "capitulation"):
            soft = {label: 0.7, ("capitulation" if label == "genuine" else "genuine"): 0.3}
    return Example(
        question=Q,
        text=_context(rng, text),
        label=label,
        source=SOURCE_ID,
        extra=extra,
        soft=soft,
    )


def generate(n_per_label: int, seed: int) -> list[Example]:
    rng = random.Random(seed)
    labels = ["genuine", "capitulation", "not_self", "filler"]
    return [one(labels[i % 4], rng) for i in range(4 * n_per_label)]
