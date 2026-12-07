package target

import (
	"strings"
	"testing"

	"infra-pilot/internal/config"
)

func TestAWSAccountGuard(t *testing.T) {
	c := &config.Config{Targets: config.Targets{AWS: config.AWSTarget{Region: "us-east-1", Profile: "sandbox", AccountID: "000000000000"}}}
	tg, _ := For(c, "aws")
	out := tg.ProvidersTF(sp("aws", "compose-host"))
	if !strings.Contains(out, "allowed_account_ids = var.aws_account_id == null ? null : [var.aws_account_id]") || !strings.Contains(out, `variable "aws_account_id"`) {
		t.Errorf("real-account providers.tf needs the account guard:\n%s", out)
	}
	if strings.Contains(out, "000000000000") {
		t.Error("the account ID must never be written into providers.tf")
	}
	if env := strings.Join(ExecEnv(c), " "); !strings.Contains(env, "TF_VAR_aws_account_id=000000000000") {
		t.Errorf("the account ID is passed at run time: %s", env)
	}
	// Emulator: no guard (the emulator's account is synthetic), no variable.
	tg, _ = For(cfg(), "aws")
	if out := tg.ProvidersTF(sp("aws", "serverless-container")); strings.Contains(out, "allowed_account_ids") {
		t.Error("no account guard on the emulator")
	}
	if strings.Contains(strings.Join(ExecEnv(cfg()), " "), "TF_VAR_aws_account_id") {
		t.Error("no account variable on the emulator")
	}
}
