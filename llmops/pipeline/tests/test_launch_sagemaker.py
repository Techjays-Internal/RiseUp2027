"""launch_sagemaker.py guards (SEC-02) and the pinned model revision (SEC-10). No AWS calls."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import launch_sagemaker as ls  # noqa: E402
from train import MODELS  # noqa: E402


def test_profile_defaults_to_default():
    assert ls.aws_profile({}) == "default"
    assert ls.aws_profile({"AWS_PROFILE": "sandbox"}) == "sandbox"


@pytest.mark.parametrize("env", [
    {"AWS_PROFILE": "infra-pilot"},
    {"AWS_PROFILE": "techjays-parent", "INFRA_PILOT_DENY_PROFILES": "foo,techjays-parent"},
    {"AWS_PROFILE": "bar", "INFRA_PILOT_DENY_PROFILES": "foo bar"},
])
def test_parent_account_profiles_are_refused(env):
    with pytest.raises(SystemExit, match="refused"):
        ls.aws_profile(env)


def test_account_check_is_mandatory():
    with pytest.raises(SystemExit, match="EXPECTED_AWS_ACCOUNT"):
        ls.check_account("111111111111", {})
    with pytest.raises(SystemExit, match="unexpected AWS account"):
        ls.check_account("111111111111", {"EXPECTED_AWS_ACCOUNT": "222222222222"})
    ls.check_account("222222222222", {"EXPECTED_AWS_ACCOUNT": "222222222222"})


@pytest.mark.parametrize("model", sorted(MODELS))
def test_hyperparameters_pin_the_model_revision(model):
    hp = ls.hyperparameters(model, "b", "j", "us-east-1")
    assert hp["model"] == MODELS[model]["hf"] and hp["revision"] == MODELS[model]["revision"]
    assert len(hp["revision"]) == 40


def test_train_peft_uses_the_revision_in_both_loads():
    src = (Path(ls.__file__).parent / "sagemaker" / "train_peft.py").read_text()
    assert '"--revision"' in src
    assert "AutoTokenizer.from_pretrained(a.model, revision=a.revision)" in src
    assert "AutoModelForCausalLM.from_pretrained(a.model, revision=a.revision," in src
