"""Tools for the infra agent.

Every tool is deterministic. The model decides what to call; the tools decide what is
allowed. Reads are confined to the app repo the agent was pointed at, writes to
apps/<app>/ and envs/<app>/<env>/ in this infra repo. There is no apply tool: a person
runs `make deploy` after reading the review.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import yaml
from google.adk.tools import ToolContext

INFRA_ROOT = Path(os.environ.get("INFRA_ROOT", Path(__file__).resolve().parents[2])).resolve()
MODULES = INFRA_ROOT / "modules"
SKIP_DIRS = {"node_modules", ".git", ".next", ".venv", "venv", "dist", "build", ".turbo", ".vercel", "coverage", ".terraform"}
TEXT_SUFFIXES = {".ts", ".tsx", ".js", ".mjs", ".cjs", ".jsx", ".py", ".go", ".rb", ".java", ".kt", ".json",
                 ".yaml", ".yml", ".toml", ".md", ".sql", ".env", ".example", ".txt", ".sh", ".tf", ".hcl", ""}
NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,11}$")
ENVS = {"dev", "stage", "staging", "prod"}
SECRET_NAME_RE = re.compile(r"(KEY|SECRET|TOKEN|PASSWORD|PASS|DSN|KEK|PRIVATE|CREDENTIAL|AUTH)(_|$)")
# Values that look like real credentials. Used to refuse writes, never to print them.
SECRET_VALUE_RE = re.compile(
    r"(sk-ant-[A-Za-z0-9_-]{10,}|sk-[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----|ghp_[A-Za-z0-9]{30,}|xox[abp]-[A-Za-z0-9-]{10,}|sbp_[A-Za-z0-9]{20,})"
)
FORBIDDEN_TF_RE = re.compile(r'(provisioner\s+"|local-exec|remote-exec|data\s+"external"|resource\s+"null_resource")')

# Vercel function region -> nearest Supabase region.
VERCEL_TO_SUPABASE = {
    "syd1": "ap-southeast-2", "sin1": "ap-southeast-1", "bom1": "ap-south-1", "hnd1": "ap-northeast-1",
    "icn1": "ap-northeast-2", "iad1": "us-east-1", "cle1": "us-east-2", "sfo1": "us-west-1", "pdx1": "us-west-2",
    "fra1": "eu-central-1", "dub1": "eu-west-1", "lhr1": "eu-west-2", "cdg1": "eu-west-3", "arn1": "eu-north-1",
    "gru1": "sa-east-1", "yul1": "ca-central-1",
}


# ---------------------------------------------------------------- helpers

def _repo(tool_context: ToolContext) -> Path:
    path = tool_context.state.get("repo_path")
    if not path:
        raise ValueError("No repo yet. Call scan_repo(repo_path) first.")
    return Path(path)


def _inside(root: Path, rel: str) -> Path:
    p = (root / rel).resolve()
    if p != root and root not in p.parents:
        raise ValueError(f"{rel} is outside {root.name}")
    return p


def _env_dir(app: str, env: str) -> Path:
    if not NAME_RE.match(app):
        raise ValueError("app must be 2-12 chars: lowercase letters, digits, hyphens")
    if env not in ENVS:
        raise ValueError(f"env must be one of {sorted(ENVS)}")
    return INFRA_ROOT / "envs" / app / env


def _walk(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            p = Path(dirpath) / f
            if p.suffix in TEXT_SUFFIXES or f.startswith(".env"):
                yield p


def _lines(p: Path):
    try:
        if p.stat().st_size > 1_000_000:
            return []
        return p.read_text(errors="replace").splitlines()
    except OSError:
        return []


def _run(cmd: list[str], cwd: Path, timeout: int = 600) -> tuple[int, str]:
    env = dict(os.environ, TF_IN_AUTOMATION="1", TF_PLUGIN_CACHE_DIR=os.path.expanduser("~/.terraform.d/plugin-cache"))
    if cmd[:2] in (["terraform", "init"], ["terraform", "validate"], ["terraform", "fmt"]):
        # Offline checks never see cloud credentials (the laptop's default AWS profile is a client's
        # account) and use their own data dir, so a root connected to real state isn't touched.
        env.update(AWS_PROFILE="", AWS_CONFIG_FILE="/dev/null", AWS_SHARED_CREDENTIALS_FILE="/dev/null",
                   AWS_ACCESS_KEY_ID="", AWS_SECRET_ACCESS_KEY="", AWS_EC2_METADATA_DISABLED="true",
                   TF_DATA_DIR=".terraform-ci")
    Path(env["TF_PLUGIN_CACHE_DIR"]).mkdir(parents=True, exist_ok=True)
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env)
    out = (r.stdout + r.stderr).strip()
    out = re.sub(r"\x1b\[[0-9;]*m", "", out)
    return r.returncode, out[-6000:]


# ---------------------------------------------------------------- repo tools (read-only)

def scan_repo(repo_path: str, tool_context: ToolContext) -> dict:
    """Scan an application repository and return facts about how it is built, hosted and
    configured, each with the file (and line where useful) it came from. Call this first.

    Args:
        repo_path: Absolute path to the application repository on this machine.
    """
    root = Path(repo_path).expanduser().resolve()
    if not root.is_dir():
        return {"error": f"{root} is not a directory"}
    tool_context.state["repo_path"] = str(root)
    rel = lambda p: str(p.relative_to(root))  # noqa: E731
    facts: dict = {"repo": str(root), "files": {}, "hosting": {}, "runtime": {}, "env_vars": {}, "deploy_rules": []}

    markers = ["package.json", "pnpm-lock.yaml", "yarn.lock", "package-lock.json", "Dockerfile", "docker-compose.yml",
               "vercel.json", "netlify.toml", "fly.toml", "app.yaml", "trigger.config.ts", "supabase/config.toml",
               "prisma/schema.prisma", "requirements.txt", "pyproject.toml", "go.mod", ".env.example", ".mcp.json",
               "CLAUDE.md", "AGENTS.md", "README.md"]
    facts["files"] = {m: (root / m).exists() for m in markers}
    migrations = sorted((root / "supabase" / "migrations").glob("*.sql")) if (root / "supabase" / "migrations").is_dir() else []
    facts["files"]["supabase/migrations"] = f"{len(migrations)} files" if migrations else False
    facts["files"]["ci_workflows"] = [rel(p) for p in sorted((root / ".github" / "workflows").glob("*.y*ml"))] if (root / ".github" / "workflows").is_dir() else []

    pkg_path = root / "package.json"
    if pkg_path.exists():
        pkg = json.loads(pkg_path.read_text())
        deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
        interesting = ["next", "react", "@supabase/supabase-js", "@supabase/ssr", "@trigger.dev/sdk", "prisma", "pg",
                       "drizzle-orm", "ai", "@ai-sdk/anthropic", "@ai-sdk/openai", "openai", "@anthropic-ai/sdk",
                       "@pipedream/sdk", "playwright", "redis", "ioredis", "bullmq", "@google-cloud/storage", "@aws-sdk/client-s3"]
        facts["runtime"]["package.json"] = {
            "name": pkg.get("name"),
            "scripts": {k: v for k, v in pkg.get("scripts", {}).items() if k in ("dev", "build", "start", "verify", "test")},
            "key_dependencies": {d: deps[d] for d in interesting if d in deps},
            "engines": pkg.get("engines"),
        }
        facts["runtime"]["package_manager"] = ("pnpm" if (root / "pnpm-lock.yaml").exists() else
                                               "yarn" if (root / "yarn.lock").exists() else "npm")

    vj = root / "vercel.json"
    if vj.exists():
        facts["hosting"]["vercel.json"] = json.loads(vj.read_text())
    tc = root / "trigger.config.ts"
    if tc.exists():
        for i, line in enumerate(_lines(tc), 1):
            m = re.search(r'\b(project|runtime|maxDuration)\s*:\s*"?([\w.-]+)"?', line)
            if m and not line.strip().startswith(("//", "*")):
                facts["hosting"].setdefault("trigger.config.ts", {})[m.group(1)] = f"{m.group(2)}  (trigger.config.ts:{i})"
    mcp = root / ".mcp.json"
    if mcp.exists():
        m = re.search(r"project_ref=([a-z0-9]+)", mcp.read_text())
        if m:
            facts["hosting"]["existing_supabase_project_ref"] = f"{m.group(1)}  (.mcp.json)"
    for wf in facts["files"]["ci_workflows"]:
        for i, line in enumerate(_lines(root / wf), 1):
            m = re.search(r"node-version:\s*['\"]?([\d.x]+)", line)
            if m:
                facts["runtime"]["node_version_in_ci"] = f"{m.group(1)}  ({wf}:{i})"

    # Environment variables: declared in .env.example and read in code.
    declared = {}
    ex = root / ".env.example"
    section = ""
    for i, line in enumerate(_lines(ex), 1):
        s = line.strip()
        m = re.match(r"^#?\s*([A-Z][A-Z0-9_]+)=", s)
        if m:
            declared[m.group(1)] = {"declared_at": f".env.example:{i}", "commented_out": s.startswith("#"), "section": section}
        elif s.startswith("#") and len(s) > 3:
            section = s.lstrip("# ").strip()[:80]
    used: dict[str, dict] = {}
    pat = re.compile(r"process\.env\.([A-Z][A-Z0-9_]+)|process\.env\[['\"]([A-Z][A-Z0-9_]+)['\"]\]|os\.(?:environ\.get|getenv|environ\[)\(?['\"]([A-Z][A-Z0-9_]+)")
    for p in _walk(root):
        r = rel(p)
        if r.startswith((".env", "docs/")):
            continue
        for i, line in enumerate(_lines(p), 1):
            for m in pat.finditer(line):
                name = next(g for g in m.groups() if g)
                u = used.setdefault(name, {"count": 0, "first": f"{r}:{i}", "in_app_code": False, "first_app": None})
                u["count"] += 1
                if re.match(r"(src|app|lib|pages|server|trigger\.config)", r) and not re.search(r"\.(test|spec)\.|/__tests__/|\.e2e\.|\.integration\.", r):
                    u["in_app_code"] = True
                    u["first_app"] = u["first_app"] or f"{r}:{i}"
    for name in sorted(set(declared) | set(used)):
        if name in ("NODE_ENV",):
            continue
        u = used.get(name, {})
        kind = "public" if name.startswith("NEXT_PUBLIC_") else "secret" if SECRET_NAME_RE.search(name) else "config"
        facts["env_vars"][name] = {
            "kind": kind,
            **declared.get(name, {}),
            "reads": u.get("count", 0),
            "read_by_app_code": u.get("in_app_code", False),
            "app_code_read_at": u.get("first_app"),
            "other_read_at": None if u.get("first_app") else u.get("first"),
        }

    # Deployment rules the repo's owners wrote down. These bind the plan.
    rule_re = re.compile(r"(deploy|production|\bprod\b|region|preview|staging|service.role|tenant|onboard|\bkey\b|secret|branch|worker|cron|schedule)", re.I)
    must_re = re.compile(r"(never|only|must|refuse|do not|don't)", re.I)
    docs = [root / f for f in ("CLAUDE.md", "AGENTS.md", "README.md")] + sorted((root / "docs").rglob("*.md"))[:60] if (root / "docs").is_dir() else [root / f for f in ("CLAUDE.md", "AGENTS.md", "README.md")]
    docs = [d for d in docs if not re.search(r"(BUILD-LOG|CHANGELOG|research|analysis|brand)", str(d))]
    for d in docs:
        for i, line in enumerate(_lines(d), 1):
            s = line.strip()
            if rule_re.search(s) and must_re.search(s) and 20 < len(s) < 400:
                facts["deploy_rules"].append(f"{rel(d)}:{i}: {s}")
            if len(facts["deploy_rules"]) >= 40:
                break
    return facts


def read_repo_file(path: str, tool_context: ToolContext, start_line: int = 1, max_lines: int = 200) -> dict:
    """Read part of a file in the app repo, with line numbers for citing evidence.

    Args:
        path: File path relative to the repo root.
        start_line: First line to return (1-based).
        max_lines: Number of lines to return, at most 400.
    """
    root = _repo(tool_context)
    p = _inside(root, path)
    if not p.is_file():
        return {"error": f"{path} is not a file"}
    if p.name.startswith(".env") and p.name != ".env.example":
        return {"error": "Refused: real .env files hold secrets. Use .env.example."}
    lines = _lines(p)
    start = max(start_line, 1)
    chunk = lines[start - 1:start - 1 + min(max_lines, 400)]
    return {"path": path, "total_lines": len(lines), "text": "\n".join(f"{start + i}: {l}" for i, l in enumerate(chunk))}


def list_repo_dir(tool_context: ToolContext, path: str = ".") -> dict:
    """List a directory in the app repo.

    Args:
        path: Directory relative to the repo root.
    """
    root = _repo(tool_context)
    p = _inside(root, path)
    if not p.is_dir():
        return {"error": f"{path} is not a directory"}
    items = sorted(x.name + ("/" if x.is_dir() else "") for x in p.iterdir() if x.name not in SKIP_DIRS)
    return {"path": path, "entries": items[:300]}


def search_repo(pattern: str, tool_context: ToolContext, path_prefix: str = "") -> dict:
    """Search the app repo with a regular expression. Returns up to 60 matches as path:line: text.

    Args:
        pattern: Python regular expression.
        path_prefix: Only search under this folder, for example "src/lib".
    """
    root = _repo(tool_context)
    base = _inside(root, path_prefix) if path_prefix else root
    rx = re.compile(pattern)
    hits = []
    for p in _walk(base):
        if p.name.startswith(".env") and p.name != ".env.example":
            continue
        for i, line in enumerate(_lines(p), 1):
            if rx.search(line):
                hits.append(f"{p.relative_to(root)}:{i}: {line.strip()[:200]}")
                if len(hits) >= 60:
                    return {"matches": hits, "truncated": True}
    return {"matches": hits, "truncated": False}


class _ComposeLoader(yaml.SafeLoader):
    """Compose files use !reset and !override; read them as plain values."""


for _tag in ("!reset", "!override"):
    _ComposeLoader.add_constructor(_tag, lambda loader, node: (
        loader.construct_sequence(node) if isinstance(node, yaml.SequenceNode)
        else loader.construct_mapping(node) if isinstance(node, yaml.MappingNode)
        else loader.construct_scalar(node)))


def read_compose(path: str, tool_context: ToolContext) -> dict:
    """Parse a Docker Compose file from the app repo into what infrastructure must provide:
    per service its image or build, command, published ports, health check, volumes,
    dependencies, profiles (off unless asked for), restart policy, and the names (never
    values) of the environment variables it gets. Also the named volumes and networks.

    Args:
        path: Compose file relative to the repo root, for example docker-compose.yml.
    """
    root = _repo(tool_context)
    p = _inside(root, path)
    if not p.is_file():
        return {"error": f"{path} is not a file"}
    try:
        doc = yaml.load(p.read_text(), Loader=_ComposeLoader) or {}
    except yaml.YAMLError as e:
        return {"error": f"cannot parse: {e}"}
    tool_context.state["compose_read"] = sorted(set(tool_context.state.get("compose_read", [])) | {path})
    out = {"file": path, "services": {}, "volumes": sorted((doc.get("volumes") or {}).keys()),
           "networks": sorted((doc.get("networks") or {}).keys())}
    for name, svc in (doc.get("services") or {}).items():
        svc = svc or {}
        env = svc.get("environment") or {}
        env_names = sorted(env.keys()) if isinstance(env, dict) else sorted(str(e).split("=")[0] for e in env)
        hc = svc.get("healthcheck") or {}
        build = svc.get("build")
        out["services"][name] = {
            "image": svc.get("image"),
            "build": build if isinstance(build, str) else (build or {}).get("context"),
            "command": svc.get("command"),
            "ports": svc.get("ports"),
            "healthcheck": hc.get("test"),
            "volumes": [v if isinstance(v, str) else f"{v.get('source')}:{v.get('target')}" for v in (svc.get("volumes") or [])],
            "depends_on": sorted(svc["depends_on"].keys()) if isinstance(svc.get("depends_on"), dict) else svc.get("depends_on"),
            "profiles": svc.get("profiles"),
            "restart": svc.get("restart"),
            "env_names": env_names,
            "env_files": [e if isinstance(e, str) else e.get("path") for e in (svc.get("env_file") or [])] if isinstance(svc.get("env_file"), list) else svc.get("env_file"),
        }
    return out


# ---------------------------------------------------------------- module library

def list_modules() -> dict:
    """List the Terraform modules in our library with a one-line description of each."""
    out = {}
    for d in sorted(MODULES.iterdir()):
        if not d.is_dir():
            continue
        readme = d / "README.md"
        first = next((l.strip() for l in _lines(readme) if l.strip() and not l.startswith("#")), "") if readme.exists() else ""
        out[d.name] = first
    return {"modules": out, "source_prefix_from_env_dir": "../../../modules/<name>"}


def read_module(name: str) -> dict:
    """Read a library module's README, variables and outputs, to learn its interface before using it.

    Args:
        name: Module folder name from list_modules.
    """
    d = _inside(MODULES, name)
    if not d.is_dir():
        return {"error": f"no module {name}"}
    files = {}
    for f in ("README.md", "variables.tf", "outputs.tf", "versions.tf"):
        if (d / f).exists():
            files[f] = (d / f).read_text()
    return files


# ---------------------------------------------------------------- writes (infra repo only)

def write_profile(app: str, profile_yaml: str, tool_context: ToolContext) -> dict:
    """Write apps/<app>/profile.yaml: the record of what the app needs and why. Every decision
    needs evidence (path:line) or must be listed under assumptions.

    Args:
        app: Short app name, for example irona.
        profile_yaml: The full YAML document.
    """
    if not NAME_RE.match(app):
        return {"error": "app must be 2-12 chars: lowercase letters, digits, hyphens"}
    if SECRET_VALUE_RE.search(profile_yaml):
        return {"error": "Refused: the profile contains something that looks like a credential. List secrets by name only."}
    try:
        doc = yaml.safe_load(profile_yaml)
    except yaml.YAMLError as e:
        return {"error": f"Invalid YAML: {e}"}
    missing = [k for k in ("app", "platform", "evidence") if k not in (doc or {})]
    if missing:
        return {"error": f"Profile is missing: {missing}"}
    if not doc["evidence"]:
        return {"error": "evidence is empty: every decision needs a path:line source"}
    if "compose" in str(doc.get("platform", "")):
        repo = Path(tool_context.state.get("repo_path", "."))
        needed = sorted(p.name for p in repo.glob("docker-compose*.y*ml"))
        missing = [f for f in needed if f not in tool_context.state.get("compose_read", [])]
        if missing:
            return {"error": f"Read the Compose spec first: call read_compose on {missing}. A server file can turn "
                             "services on or change settings (bos-staging run 1 missed the Gmail reader and the auth mode)."}
    path = INFRA_ROOT / "apps" / app / "profile.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(profile_yaml.rstrip() + "\n")
    return {"written": str(path.relative_to(INFRA_ROOT))}


def write_env_file(app: str, env: str, filename: str, content: str, tool_context: ToolContext) -> dict:
    """Write one file of the environment's Terraform root at envs/<app>/<env>/<filename>.
    Allowed: *.tf files, secrets.txt (one secret ID per line) and REVIEW.md.

    Args:
        app: Short app name.
        env: dev, stage or prod.
        filename: For example main.tf, variables.tf, versions.tf, outputs.tf, secrets.txt, REVIEW.md.
        content: Full file content.
    """
    d = _env_dir(app, env)
    if not re.match(r"^([a-z0-9_-]+\.tf|secrets\.txt|REVIEW\.md)$", filename):
        return {"error": "filename must be <name>.tf, secrets.txt or REVIEW.md"}
    if SECRET_VALUE_RE.search(content):
        return {"error": "Refused: content looks like it contains a credential. Reference secrets by ID instead."}
    if filename.endswith(".tf") and FORBIDDEN_TF_RE.search(content):
        return {"error": "Refused: provisioners, null_resource and external data sources run arbitrary commands."}
    if filename == "REVIEW.md":
        listed = set((d / "secrets.txt").read_text().split()) if (d / "secrets.txt").exists() else set()
        in_review = set(re.findall(r"make secret ID=([a-z0-9-]+)", content))
        if in_review != listed:
            return {"error": "The review's `make secret ID=…` lines must match secrets.txt exactly.",
                    "only_in_review": sorted(in_review - listed), "missing_from_review": sorted(listed - in_review)}
        # Every path:line citation must exist in the app repo, and evidence comes from the app, not our skills.
        repo_root = Path(tool_context.state.get("repo_path", "")) if tool_context.state.get("repo_path") else None
        bad_cites = []
        for m in re.finditer(r"`?([A-Za-z0-9_][A-Za-z0-9_./-]*\.[A-Za-z0-9]+):(\d+)(?:-\d+)?`?", content):
            path, line = m.group(1), int(m.group(2))
            if path.startswith(("skills/", "platforms/")) or path in ("01-role-and-never.md", "02-workflow.md", "03-conventions.md", "04-review.md"):
                bad_cites.append(f"{path}:{line} is our own skill file; cite the app repo")
            elif repo_root:
                f = repo_root / path
                if not f.is_file():
                    bad_cites.append(f"{path}:{line}: no such file in the app repo")
                elif line > len(_lines(f)):
                    bad_cites.append(f"{path}:{line}: the file has only {len(_lines(f))} lines")
        if bad_cites:
            return {"error": "Citations must point at real lines in the app repo. Re-read them with read_repo_file.",
                    "bad_citations": bad_cites[:15]}
        if re.search(r"aws ssm put-parameter(?![^\n`]*--overwrite)", content):
            return {"error": "The parameters already exist (created as \"unset\"), so every `aws ssm put-parameter` "
                             "command in the review needs --overwrite or it fails."}
        # Live projects the repo is wired to: the review must warn that repo commands hit them.
        repo = tool_context.state.get("repo_path")
        tc = Path(repo) / "trigger.config.ts" if repo else None
        if tc and tc.exists():
            m = re.search(r'project:\s*"(proj_[a-z0-9]+)"', tc.read_text())
            if m and m.group(1) not in content:
                return {"error": f"trigger.config.ts points at live Trigger.dev project {m.group(1)}. The review must name it and "
                                 "say how this environment's worker deploys to a NEW project instead (and which env vars that "
                                 "project needs), because `npx trigger.dev deploy` from this repo would hit the live one."}
    d.mkdir(parents=True, exist_ok=True)
    (d / filename).write_text(content.rstrip() + "\n")
    return {"written": str((d / filename).relative_to(INFRA_ROOT))}


def read_env_files(app: str, env: str) -> dict:
    """Read back every file in envs/<app>/<env>/ (to fix errors or review what was written).

    Args:
        app: Short app name.
        env: dev, stage or prod.
    """
    d = _env_dir(app, env)
    if not d.is_dir():
        return {"files": {}}
    return {"files": {p.name: p.read_text() for p in sorted(d.iterdir())
                      if p.is_file() and (p.suffix in (".tf", ".md") or p.name == "secrets.txt")}}


# ---------------------------------------------------------------- checks

def terraform_validate(app: str, env: str) -> dict:
    """Format and validate the environment's Terraform without touching any cloud.
    Fix every error it reports, then run it again.

    Args:
        app: Short app name.
        env: dev, stage or prod.
    """
    d = _env_dir(app, env)
    if not any(d.glob("*.tf")):
        return {"ok": False, "output": "no .tf files yet"}
    _run(["terraform", "fmt"], d)
    code, out = _run(["terraform", "init", "-backend=false", "-input=false", "-no-color"], d)
    if code:
        return {"ok": False, "stage": "init", "output": out}
    code, out = _run(["terraform", "validate", "-json", "-no-color"], d)
    try:
        v = json.loads(out)
        diags = [f"{x['severity']}: {x['summary']} {x.get('detail', '')} "
                 f"({x.get('range', {}).get('filename', '?')}:{x.get('range', {}).get('start', {}).get('line', '?')})"
                 for x in v.get("diagnostics", [])]
        return {"ok": v.get("valid", False), "diagnostics": diags}
    except json.JSONDecodeError:
        return {"ok": code == 0, "output": out}


def policy_check(app: str, env: str, tool_context: ToolContext) -> dict:
    """Run our deterministic policy checks on the environment's Terraform: pinned providers,
    remote state, no secret literals, sensitive variables, region next to the database,
    local modules only, and secrets listed. Fix every 'error'; explain any 'warn' in the review.

    Args:
        app: Short app name.
        env: dev, stage or prod.
    """
    d = _env_dir(app, env)
    tf = {p.name: p.read_text() for p in d.glob("*.tf")}
    allt = "\n".join(tf.values())
    findings = []

    def add(sev, rule, msg):
        findings.append({"severity": sev, "rule": rule, "message": msg})

    # Every version inside required_providers, whatever the layout (one line or several).
    rp = re.search(r"required_providers\s*\{(.*?)\n\s*\}\s*\n", allt, re.S)
    for m in re.finditer(r'(\w+)\s*=\s*\{([^{}]*)\}', rp.group(1) if rp else ""):
        ver = re.search(r'version\s*=\s*"([^"]+)"', m.group(2))
        if not ver or not re.match(r"^\d+\.\d+\.\d+$", ver.group(1)):
            add("error", "pinned-providers", f'provider {m.group(1)} must pin an exact version like "1.2.3" (found {ver.group(1) if ver else "none"})')
    if 'required_providers' not in allt:
        add("error", "pinned-providers", "no required_providers block")
    is_aws = "hashicorp/aws" in allt
    if is_aws and not re.search(r'backend\s+"s3"\s*\{\s*\}', allt):
        add("error", "remote-state", 'AWS roots declare backend "s3" {} (scripts/aws/tf.sh passes bucket, key, region and use_lockfile)')
    if not is_aws and not re.search(r'backend\s+"gcs"\s*\{', allt):
        add("error", "remote-state", 'root must declare backend "gcs" {} (scripts/plan.sh passes bucket and prefix)')
    if is_aws:
        if not re.search(r"allowed_account_ids\s*=\s*\[\s*var\.aws_account_id\s*\]", allt):
            add("error", "account-guard", "the aws provider must set allowed_account_ids = [var.aws_account_id]")
        for bad in ("/salesops-v15", "/salesops-dev", "851725643801",
                    *os.environ.get("FORBIDDEN_ACCOUNT_IDS", "").split()):
            if bad in allt and "contains([" not in allt.split(bad)[0][-200:]:
                add("error", "production-refs", f"{bad} is a production or client identifier; sandbox environments never reference it")
        if not re.search(r"default_tags\s*\{", allt):
            add("error", "tags", "the aws provider must set default_tags (project, env, managed-by)")
        # The same gate CI runs: checkov built-ins plus our own rules.
        ck = INFRA_ROOT / "tools" / ".venv" / "bin" / "checkov"
        if ck.exists():
            report = d / ".checkov.json"
            with open(report, "w") as fh:
                subprocess.run([str(ck), "-d", str(d), "--framework", "terraform", "--external-checks-dir",
                                str(INFRA_ROOT / "policy" / "checkov"), "--download-external-modules", "false",
                                "--skip-download", "--quiet", "-o", "json"], cwd=INFRA_ROOT, stdout=fh,
                               stderr=subprocess.DEVNULL, timeout=600)
            excepted = (INFRA_ROOT / "policy" / "EXCEPTIONS.md").read_text() if (INFRA_ROOT / "policy" / "EXCEPTIONS.md").exists() else ""
            try:
                data = json.loads(report.read_text() or "{}")
                data = data[0] if isinstance(data, list) else data
                fails = data.get("results", {}).get("failed_checks", [])
            except (ValueError, json.JSONDecodeError):
                fails = []
                add("error", "checkov", "checkov did not produce a readable report; the gate did not run")
            finally:
                report.unlink(missing_ok=True)
            for f in fails:
                sev = "warn" if f["check_id"] in excepted else "error"
                note = " (listed in policy/EXCEPTIONS.md, awaiting the lead's decision)" if sev == "warn" else ""
                add(sev, f"checkov:{f['check_id']}", f"{f['resource']}: {f['check_name']}{note}")
    if SECRET_VALUE_RE.search(allt):
        add("error", "no-secret-literals", "a value that looks like a credential is in the Terraform")
    for m in re.finditer(r'variable\s+"([^"]+)"\s*\{(.*?)\n\}', allt, re.S):
        name, body = m.group(1), m.group(2)
        if SECRET_NAME_RE.search(name.upper()) and "sensitive" not in body:
            add("error", "sensitive-vars", f"variable {name} looks secret but is not sensitive = true")
        if "description" not in body:
            add("warn", "descriptions", f"variable {name} has no description")
    for m in re.finditer(r'module\s+"([^"]+)"\s*\{[^}]*?source\s*=\s*"([^"]+)"', allt, re.S):
        if not m.group(2).startswith("../../../modules/"):
            add("error", "local-modules", f'module "{m.group(1)}" source {m.group(2)} is not from our library (../../../modules/<name>)')
    ids = re.findall(r'secret\s*=\s*"([a-z0-9-]+)"', allt)
    listed = set((d / "secrets.txt").read_text().split()) if (d / "secrets.txt").exists() else set()
    for sid in ids:
        if sid not in listed:
            add("error", "secrets-listed", f"secret {sid} is read but not listed in secrets.txt")
    # Region: the app's own vercel.json is the source of truth.
    repo = tool_context.state.get("repo_path")
    vj = Path(repo) / "vercel.json" if repo else None
    if vj and vj.exists():
        regions = json.loads(vj.read_text()).get("regions", [])
        for r in regions:
            if f'"{r}"' not in allt:
                add("error", "region", f"vercel.json pins region {r} but the Terraform doesn't use it")
            sb = VERCEL_TO_SUPABASE.get(r)
            if sb and "supabase" in allt and f'"{sb}"' not in allt:
                add("error", "region", f"functions run in {r}; the Supabase project should be in {sb} to keep queries local")
    # Invented values: a deploy with a made-up URL or ID looks fine and fails at runtime.
    # Descriptions and error messages are prose for people, not values.
    values_only = "\n".join(l for l in allt.splitlines() if not re.match(r"\s*(description|error_message)\s*=", l))
    for m in re.finditer(r'"([^"\n]*?(example\.(com|org|net)|changeme|change-me|dummy|placeholder|todo|xxxx|123456789|your[-_ ]|replace[-_ ]?me|<[a-z_ -]+>)[^"\n]*?)"', values_only, re.I):
        add("error", "no-invented-values", f'"{m.group(1)}" looks made up. A value nobody gave you is hand-filled: read it from Secret Manager and list it in secrets.txt')
    # Email addresses in config are personal data and often grant access (allowlists).
    for m in re.finditer(r'[\w.+-]+@[\w-]+\.[\w.-]+', values_only):
        if not m.group(0).endswith(".gserviceaccount.com"):
            add("error", "no-personal-data", f"email address {m.group(0)} in Terraform. Allowlists and contacts are hand-filled, never copied from docs")
    # secrets.txt must match what the Terraform reads, in both directions.
    referenced = set(re.findall(r'data\s+"google_secret_manager_secret_version"[^{]*\{[^}]*?secret\s*=\s*"([a-z0-9-]+)"', allt, re.S))
    for sid in sorted(listed - referenced):
        add("error", "secrets-listed", f"{sid} is in secrets.txt but the Terraform never reads it")
    # A Supabase project with no sign-in method is a deploy nobody can use.
    if "modules/supabase-project" in allt and not re.search(r"(google_oauth|azure_oauth)\s*=", allt) \
            and not re.search(r"disable_email_signup\s*=\s*false", allt):
        add("error", "auth", "the Supabase project has no sign-in method: email sign-up is off by default and no OAuth provider is set")
    if env in ("stage", "prod") and re.search(r'instance_size\s*=\s*"micro"', allt):
        add("warn", "sizing", "micro Supabase instance outside dev; the repo's onboarding doc mentions Medium/Large under load")
    return {"passed": not any(f["severity"] == "error" for f in findings), "findings": findings}


def terraform_plan(app: str, env: str) -> dict:
    """Run a real terraform plan (read-only against the clouds) and return the summary.
    Needs config.env, cloud credentials and filled secrets; reports clearly what is missing.

    Args:
        app: Short app name.
        env: dev, stage or prod.
    """
    d = _env_dir(app, env)
    allt = "\n".join(p.read_text() for p in d.glob("*.tf"))
    missing = []
    if "hashicorp/aws" in allt:
        if not (INFRA_ROOT / "config.aws.env").exists():
            missing.append("config.aws.env (copy config.aws.env.example: sandbox account, profile, state bucket)")
        prof = os.environ.get("AWS_PROFILE", "")
        if prof in ("", "default"):
            missing.append("AWS_PROFILE set to the sandbox profile (never default: it is a client's account)")
        if missing:
            return {"ran": False, "missing": missing, "note": "A person must provide these; never ask for their values in chat."}
        code, out = _run([str(INFRA_ROOT / "scripts" / "aws" / "tf.sh"), "plan", app, env], INFRA_ROOT, timeout=900)
        return {"ran": True, "ok": code == 0, "output": out}
    if not (INFRA_ROOT / "config.env").exists():
        missing.append("config.env (copy config.env.example)")
    if "vercel/vercel" in allt and not os.environ.get("VERCEL_API_TOKEN"):
        missing.append("VERCEL_API_TOKEN")
    if "supabase/supabase" in allt and not os.environ.get("SUPABASE_ACCESS_TOKEN"):
        missing.append("SUPABASE_ACCESS_TOKEN")
    if missing:
        return {"ran": False, "missing": missing,
                "note": "A person must provide these; never ask for their values in chat."}
    code, out = _run([str(INFRA_ROOT / "scripts" / "plan.sh"), app, env], INFRA_ROOT, timeout=900)
    return {"ran": True, "ok": code == 0, "output": out}
