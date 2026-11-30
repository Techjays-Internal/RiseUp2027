"""Deterministic DevOps checklist — no LLM involved. Each check inspects the
repo filesystem directly and returns a status + evidence + a fallback
recommendation (used if the LLM is unavailable when the agent later tries to
explain or draft a fix for it).
"""

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Check:
    id: str
    label: str
    status: str  # PRESENT | PARTIAL | MISSING
    evidence: str
    recommendation: str = ""
    auto_fixable: bool = False  # True only for checks with a safe, mechanical fix


def _exists(root: Path, *parts: str) -> bool:
    return (root / Path(*parts)).exists()


def _read(root: Path, *parts: str) -> str:
    p = root / Path(*parts)
    return p.read_text() if p.exists() else ""


def run_all(root: Path) -> list[Check]:
    checks: list[Check] = []

    # 1. Containerization
    backend_dockerfile = _exists(root, "backend", "Dockerfile")
    frontend_dockerfile = _exists(root, "frontend", "Dockerfile")
    if backend_dockerfile and frontend_dockerfile:
        status, evidence = "PRESENT", "backend/Dockerfile and frontend/Dockerfile both exist."
    elif backend_dockerfile or frontend_dockerfile:
        status, evidence = "PARTIAL", "Only one of backend/Dockerfile, frontend/Dockerfile exists."
    else:
        status, evidence = "MISSING", "No Dockerfile found for either service."
    checks.append(Check("containerization", "Containerization", status, evidence,
                         "Add a Dockerfile per service."))

    # 2. Orchestration
    compose = _read(root, "docker-compose.yml")
    checks.append(Check(
        "orchestration", "One-command orchestration",
        "PRESENT" if compose else "MISSING",
        "docker-compose.yml exists and defines services." if compose else "No docker-compose.yml.",
        "Add a docker-compose.yml so the stack runs with one command.",
    ))

    # 3. Build-context hygiene
    backend_ignore = _exists(root, "backend", ".dockerignore")
    frontend_ignore = _exists(root, "frontend", ".dockerignore")
    if backend_ignore and frontend_ignore:
        status, evidence = "PRESENT", "Both services have a .dockerignore."
    elif backend_ignore or frontend_ignore:
        status, evidence = "PARTIAL", "Only one service has a .dockerignore."
    else:
        status, evidence = "MISSING", "Neither service has a .dockerignore."
    checks.append(Check("dockerignore", "Build-context hygiene", status, evidence,
                         "Add .dockerignore excluding node_modules/.venv/.env/data."))

    # 4. Secrets handling — the specific bug the earlier audit found
    config_py = _read(root, "backend", "app", "config.py")
    split_keys = "subapi_api_key" in config_py and "openai_api_key" in config_py
    gitignore = _read(root, ".gitignore")
    env_ignored = ".env" in gitignore
    if split_keys and env_ignored:
        status, evidence = "PRESENT", "config.py uses separate subapi_api_key/openai_api_key fields, and .env is gitignored."
    elif env_ignored:
        status, evidence = "PARTIAL", ".env is gitignored, but config.py may still share one key across two LLM clients."
    else:
        status, evidence = "MISSING", "No clear separation of secrets found."
    checks.append(Check("secrets", "Secrets handling", status, evidence,
                         "Use separate env vars per credential; never commit .env.", ))

    # 5. CI/CD
    workflows = list((root / ".github" / "workflows").glob("*.yml")) if _exists(root, ".github", "workflows") else []
    checks.append(Check(
        "ci", "CI/CD (test/build on push)",
        "PRESENT" if workflows else "MISSING",
        f"{len(workflows)} workflow file(s) in .github/workflows." if workflows else "No .github/workflows directory.",
        "Add a GitHub Actions workflow running pytest + evals + frontend build.",
        auto_fixable=True,
    ))

    # 6. Health checks
    main_py = _read(root, "backend", "app", "main.py")
    has_endpoint = "/api/health" in main_py
    has_compose_healthcheck = "healthcheck:" in compose
    if has_endpoint and has_compose_healthcheck:
        status, evidence = "PRESENT", "/api/health exists and compose has a healthcheck: block."
    elif has_endpoint:
        status, evidence = "PARTIAL", "/api/health exists, but docker-compose.yml has no healthcheck: block."
    else:
        status, evidence = "MISSING", "No health endpoint found."
    checks.append(Check("healthcheck", "Health checks", status, evidence,
                         "Add a compose healthcheck calling /api/health."))

    # 7. Restart policy
    has_restart = "restart:" in compose
    checks.append(Check(
        "restart_policy", "Restart policy",
        "PRESENT" if has_restart else "MISSING",
        "docker-compose.yml sets restart: on its services." if has_restart else "No restart: policy in docker-compose.yml.",
        "Add restart: unless-stopped to each service.",
    ))

    # 8. Logging / observability
    has_logging = False
    app_dir = root / "backend" / "app"
    if app_dir.exists():
        for py_file in app_dir.rglob("*.py"):
            if "import logging" in py_file.read_text():
                has_logging = True
                break
    checks.append(Check(
        "logging", "Logging / observability",
        "PRESENT" if has_logging else "MISSING",
        "Found `import logging` in the backend." if has_logging else "Backend only uses print(), no structured logging.",
        "Use stdlib logging for request/decision events (event_id, decision, confidence).",
    ))

    # 9. Dependency pinning
    requirements = _read(root, "backend", "requirements.txt")
    req_lines = [l for l in requirements.splitlines() if l.strip() and not l.strip().startswith("#")]
    pinned = [l for l in req_lines if "==" in l]
    if req_lines and len(pinned) == len(req_lines):
        status, evidence = "PRESENT", f"All {len(req_lines)} backend dependencies are pinned with ==."
    elif pinned:
        status, evidence = "PARTIAL", f"{len(pinned)}/{len(req_lines)} backend dependencies pinned with ==."
    else:
        status, evidence = "MISSING", "No backend dependencies are version-pinned."
    checks.append(Check("dependency_pinning", "Dependency pinning", status, evidence,
                         "Pin every backend dependency (pip freeze into requirements.txt)."))

    # 10. DB reproducibility
    seed_py = _read(root, "backend", "app", "coverage", "seed.py")
    has_seed = "SEED = " in seed_py or "SEED=" in seed_py
    checks.append(Check(
        "db_reproducibility", "Dataset reproducibility",
        "PRESENT" if has_seed else "MISSING",
        "seed.py uses a fixed random seed constant." if has_seed else "No fixed seed found in seed.py.",
        "Seed the RNG with a fixed constant so the dataset is byte-identical across runs.",
    ))

    # 11. Dev/prod environment parity
    has_python_version = _exists(root, ".python-version") or _exists(root, "backend", ".python-version")
    has_nvmrc = _exists(root, ".nvmrc") or _exists(root, "frontend", ".nvmrc")
    if has_python_version and has_nvmrc:
        status, evidence = "PRESENT", ".python-version and .nvmrc both present."
    elif has_python_version or has_nvmrc:
        status, evidence = "PARTIAL", "Only one of .python-version/.nvmrc present."
    else:
        status, evidence = "MISSING", "No .python-version or .nvmrc — local venv/node version isn't pinned to match the Docker images."
    checks.append(Check("env_parity", "Dev/prod environment parity", status, evidence,
                         "Add .python-version (3.12) and .nvmrc (20) matching the Dockerfiles.",
                         auto_fixable=True))

    # 12. Git repository
    checks.append(Check(
        "git_repo", "Version control",
        "PRESENT" if _exists(root, ".git") else "MISSING",
        "This is a git repository." if _exists(root, ".git") else "No .git directory — not a git repository yet.",
        "git init, so there's history and CI/CD has something to trigger on.",
        auto_fixable=True,
    ))

    # 13. LLM call tracing / observability — did we instrument what the agent
    # actually calls, not just whether it works offline?
    graph_py = _read(root, "backend", "app", "coverage", "graph.py")
    requirements = requirements or _read(root, "backend", "requirements.txt")
    has_tracing_dep = any(
        dep in requirements for dep in ("langsmith", "langfuse", "mlflow", "wandb", "traceloop")
    )
    has_call_logging = "logging" in _read(root, "backend", "app", "coverage", "llm.py")
    if has_tracing_dep:
        status, evidence = "PRESENT", "A tracing/observability package is in requirements.txt."
    elif has_call_logging:
        status, evidence = "PARTIAL", "llm.py logs around calls, but no dedicated tracing backend (LangSmith/Langfuse/MLflow)."
    else:
        status, evidence = "MISSING", "No LLM call tracing — a bad ranking or a silent fallback isn't observable after the fact."
    checks.append(Check("llm_tracing", "LLM call tracing / observability", status, evidence,
                         "Add LangSmith or Langfuse tracing around call_ranker(), or at minimum structured logging of prompt/response/latency/fallback-used per call."))

    # 14. Experiment / eval-run tracking (MLflow or equivalent) — is eval
    # history tracked over time, or does every run just print and vanish?
    has_mlflow = "mlflow" in requirements
    history_file = _exists(root, "backend", "evals", "history.jsonl")
    if has_mlflow:
        status, evidence = "PRESENT", "mlflow is a backend dependency."
    elif history_file:
        status, evidence = "PARTIAL", "evals/history.jsonl exists, but no MLflow/W&B experiment tracker."
    else:
        status, evidence = "MISSING", "evals/run_evals.py prints a pass rate each run but never persists it — no trend line across changes to the graph/prompt."
    checks.append(Check("experiment_tracking", "Experiment / eval tracking", status, evidence,
                         "At minimum, append each eval run's summary to evals/history.jsonl (timestamp, mode, pass rate, per-case results); MLflow if you want a UI and model/version registry on top.",
                         auto_fixable=True))

    # 15. Model/prompt version pinning — if the prompt or model changes, is
    # that change traceable to a specific eval result?
    has_model_pin = "MODEL = " in _read(root, "devops-agent", "llm.py") or "OPENAI_MODEL" in requirements + _read(root, "backend", ".env.example")
    checks.append(Check(
        "model_pinning", "Model/version pinning for reproducible evals",
        "PRESENT" if has_model_pin else "PARTIAL",
        "OPENAI_MODEL is an explicit, overridable setting (config.py / .env.example)." if has_model_pin
        else "Model choice isn't centrally pinned/overridable.",
        "Keep the model name in one env-overridable setting (already done) and record it alongside eval results once experiment_tracking is in place.",
    ))

    return checks
