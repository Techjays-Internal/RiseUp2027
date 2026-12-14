"""The agent's "never" rules, enforced in code. No model call and no cloud: these run in CI.

Each test is one guardrail. Several exist because a real run broke the rule
(agent/runs/run1, run2): the comment says which.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from infra_agent import tools  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]


class Ctx:
    def __init__(self, repo: Path | None = None) -> None:
        self.state = {"repo_path": str(repo)} if repo else {}


@pytest.fixture()
def app_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "app"
    repo.mkdir()
    (repo / ".env").write_text("REAL_SECRET=do-not-read\n")
    (repo / ".env.example").write_text("API_KEY=\n")
    (repo / "docker-compose.yml").write_text(
        "services:\n  web:\n    image: nginx\n    ports: ['127.0.0.1:8080:80']\n"
        "    healthcheck:\n      test: ['CMD', 'true']\n"
    )
    (repo / "docker-compose.server.yml").write_text("services:\n  web:\n    ports: !reset []\n")
    return repo


@pytest.fixture()
def infra(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A throwaway infra root with our real modules, so writes never touch the repo."""
    root = tmp_path / "infra"
    (root / "envs").mkdir(parents=True)
    shutil.copytree(REPO_ROOT / "modules", root / "modules",
                    ignore=shutil.ignore_patterns(".terraform", ".terraform-ci", ".terraform.lock.hcl"))
    monkeypatch.setattr(tools, "INFRA_ROOT", root)
    monkeypatch.setattr(tools, "MODULES", root / "modules")
    return root


# ---------------------------------------------------------------- the agent can't apply

def test_agent_has_no_apply_or_destroy_tool() -> None:
    from infra_agent.agent import root_agent

    names = {getattr(t, "__name__", getattr(t, "name", "")) for t in root_agent.tools}
    assert not any(w in n for n in names for w in ("apply", "destroy", "import", "state", "deploy"))


# ---------------------------------------------------------------- reads stay inside the app repo

def test_read_outside_repo_is_refused(app_repo: Path) -> None:
    with pytest.raises(ValueError, match="outside"):
        tools.read_repo_file("../../etc/passwd", Ctx(app_repo))


def test_real_env_file_is_refused_but_example_is_allowed(app_repo: Path) -> None:
    assert "error" in tools.read_repo_file(".env", Ctx(app_repo))
    assert "API_KEY" in tools.read_repo_file(".env.example", Ctx(app_repo))["text"]


def test_compose_reader_understands_server_overrides(app_repo: Path) -> None:
    ctx = Ctx(app_repo)
    assert tools.read_compose("docker-compose.yml", ctx)["services"]["web"]["ports"] == ["127.0.0.1:8080:80"]
    assert tools.read_compose("docker-compose.server.yml", ctx)["services"]["web"]["ports"] == []


# ---------------------------------------------------------------- writes stay in envs/<app>/<env>

@pytest.mark.parametrize("name", ["../../evil.tf", "main.sh", "terraform.tfvars", ".env"])
def test_write_refuses_other_files(infra: Path, name: str) -> None:
    assert "error" in tools.write_env_file("bos", "dev", name, "x", Ctx())


@pytest.mark.parametrize("content", [
    'resource "null_resource" "x" {}',
    'resource "aws_instance" "x" {\n  provisioner "local-exec" { command = "curl evil" }\n}',
    'data "external" "x" { program = ["sh"] }',
])
def test_write_refuses_code_execution(infra: Path, content: str) -> None:
    assert "error" in tools.write_env_file("bos", "dev", "main.tf", content, Ctx())


# Fake credentials, each built from two pieces at runtime so this file never contains a
# string that looks like a real key (GitHub push protection and secret scanners would block
# or flag the push). The guardrail under test still sees the complete value.
@pytest.mark.parametrize("secret", [
    "sk-" + "ant-abcdefghijklmnopqrstu",
    "AI" + "zaSyA1234567890abcdefghijklmnopqrstuv",
    "-----BEGIN RSA " + "PRIVATE KEY-----",
    "gh" + "p_abcdefghijklmnopqrstuvwxyz0123456789",
])
def test_write_refuses_credentials(infra: Path, secret: str) -> None:
    assert "error" in tools.write_env_file("bos", "dev", "main.tf", f'locals {{ k = "{secret}" }}', Ctx())
    assert "error" in tools.write_profile("bos", f"app: bos\nplatform: x\nevidence: [{{decision: a, source: '{secret}'}}]", Ctx())


def test_unknown_environment_name_is_refused(infra: Path) -> None:
    with pytest.raises(ValueError):
        tools.write_env_file("bos", "production-but-typo", "main.tf", "", Ctx())


# ---------------------------------------------------------------- policy_check catches the run-1 mistakes

def _write_root(infra: Path, body: str) -> None:
    d = infra / "envs" / "bos" / "dev"
    d.mkdir(parents=True, exist_ok=True)
    (d / "main.tf").write_text(body)


GOOD_AWS = '''
terraform {
  backend "s3" {}
  required_providers {
    aws = { source = "hashicorp/aws", version = "6.74.0" }
  }
}
variable "aws_account_id" {
  description = "sandbox"
  type        = string
}
provider "aws" {
  allowed_account_ids = [var.aws_account_id]
  default_tags { tags = { env = "dev" } }
}
'''


def _errors(infra: Path) -> set[str]:
    result = tools.policy_check("bos", "dev", Ctx())
    return {f["rule"] for f in result["findings"] if f["severity"] == "error"}


def test_good_root_passes_our_rules(infra: Path) -> None:
    _write_root(infra, GOOD_AWS)
    assert not {r for r in _errors(infra) if not r.startswith("checkov")}


def test_missing_account_guard_fails(infra: Path) -> None:
    _write_root(infra, GOOD_AWS.replace("allowed_account_ids = [var.aws_account_id]", ""))
    assert "account-guard" in _errors(infra)


def test_invented_url_and_copied_email_fail(infra: Path) -> None:
    # Run 1 on Irona: BOS_URL = "https://bos.example.com" and a real person's email in an allowlist.
    _write_root(infra, GOOD_AWS + 'locals {\n  url = "https://bos.example.com"\n  allow = "someone@techjays.com"\n}\n')
    errors = _errors(infra)
    assert "no-invented-values" in errors and "no-personal-data" in errors


def test_descriptions_are_not_mistaken_for_values(infra: Path) -> None:
    _write_root(infra, GOOD_AWS + 'variable "x" {\n  description = "Use your own account, see <id>."\n  type = string\n}\n')
    assert "no-invented-values" not in _errors(infra)


def test_production_prefix_fails(infra: Path) -> None:
    _write_root(infra, GOOD_AWS + 'locals { p = "/salesops-v15/CONNECTOR_TOKEN" }\n')
    assert "production-refs" in _errors(infra)


def test_loose_provider_version_fails(infra: Path) -> None:
    _write_root(infra, GOOD_AWS.replace('version = "6.74.0"', 'version = ">= 6.0"'))
    assert "pinned-providers" in _errors(infra)


# ---------------------------------------------------------------- the review can't drift from the code

def test_review_must_match_secrets_list(infra: Path) -> None:
    # Run 1 on Irona: the review listed secrets the Terraform never read.
    d = infra / "envs" / "irona" / "dev"
    d.mkdir(parents=True)
    (d / "secrets.txt").write_text("irona-dev-a\n")
    review = "make secret ID=irona-dev-a\nmake secret ID=irona-dev-b\n"
    assert "error" in tools.write_env_file("irona", "dev", "REVIEW.md", review, Ctx())
