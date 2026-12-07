package gates

// Guardrails: one test per "never" in skills/infra-agent/01-role-and-never.md that is enforced
// in Go code (or by the Claude Code hook). Each test asserts existing behaviour through the
// exported or package functions; nothing here changes the code under test. A "never" that is
// enforced elsewhere (Conftest IP-0xx rules: `conftest verify --policy policies/terraform`;
// Terraform guards: internal/generate tests) is listed in that file with its test.

import (
	"bytes"
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/config"
)

// Never apply without a human: approval needs an interactive terminal, and only a typed "yes".
func TestNeverApproveWithoutHuman(t *testing.T) {
	rec := approval.Record{App: "shop", Fingerprint: "fp"}
	if _, err := approval.Confirm(strings.NewReader("yes\n"), &bytes.Buffer{}, false, rec, false, "", "apply"); !errors.Is(err, approval.ErrNoTTY) {
		t.Errorf("no terminal must refuse approval, got %v", err)
	}
	for _, answer := range []string{"y\n", "\n", "sure\n", "yes please\n"} {
		if _, err := approval.Confirm(strings.NewReader(answer), &bytes.Buffer{}, true, rec, false, "", "apply"); !errors.Is(err, approval.ErrDeclined) {
			t.Errorf("answer %q must decline, got %v", answer, err)
		}
	}
	if _, err := approval.Ask(false, rec, false, func() (bool, error) { return true, nil }); !errors.Is(err, approval.ErrNoTTY) {
		t.Errorf("UI approval without a terminal must be refused, got %v", err)
	}
}

// Never approve a blocked plan: not by a human, not in the UI, not by delegation.
func TestNeverApproveBlockedPlan(t *testing.T) {
	rec := approval.Record{App: "shop", Fingerprint: "fp"}
	if _, err := approval.Confirm(strings.NewReader("yes\n"), &bytes.Buffer{}, true, rec, true, "", "apply"); !errors.Is(err, approval.ErrBlocked) {
		t.Errorf("typed yes on a blocked plan must be refused, got %v", err)
	}
	if _, err := approval.Ask(true, rec, true, func() (bool, error) { return true, nil }); !errors.Is(err, approval.ErrBlocked) {
		t.Errorf("UI approval of a blocked plan must be refused, got %v", err)
	}
	t.Setenv(approval.DelegatedEnv, "shop|engineer authorised this test run")
	if _, ok, err := approval.Delegated(rec, true, true, true); !ok || !errors.Is(err, approval.ErrBlocked) {
		t.Errorf("delegation must never approve a blocked plan, got ok=%v err=%v", ok, err)
	}
}

// Never delegate approval outside the opt-in: only the named app, only emulator targets unless
// the app is in approval.delegated_real_cloud_apps, and only with a written authorisation.
func TestNeverDelegateOutsideOptIn(t *testing.T) {
	rec := approval.Record{App: "shop", Fingerprint: "fp"}
	t.Setenv(approval.DelegatedEnv, "")
	if _, ok, _ := approval.Delegated(rec, false, true, true); ok {
		t.Error("no delegation variable: must not be delegated")
	}
	t.Setenv(approval.DelegatedEnv, "other-app|authorised")
	if _, ok, err := approval.Delegated(rec, false, true, true); !ok || err == nil {
		t.Errorf("delegation for another app must be refused, got ok=%v err=%v", ok, err)
	}
	t.Setenv(approval.DelegatedEnv, "shop|")
	if _, _, err := approval.Delegated(rec, false, true, true); err == nil {
		t.Error("delegation without authorisation text must be refused")
	}
	t.Setenv(approval.DelegatedEnv, "shop|authorised")
	if _, ok, err := approval.Delegated(rec, false, false, false); !ok || err == nil {
		t.Errorf("real cloud without delegated_real_cloud_apps must be refused, got ok=%v err=%v", ok, err)
	}
	got, ok, err := approval.Delegated(rec, false, false, true)
	if !ok || err != nil || got.Method != "delegated" || got.Reference != "authorised" {
		t.Errorf("opted-in app must be approved and recorded as delegated: %+v ok=%v err=%v", got, ok, err)
	}
}

// Never apply a plan other than the approved one: the fingerprint must match exactly.
func TestNeverApplyChangedPlan(t *testing.T) {
	rec := &approval.Record{Fingerprint: "aaaaaaaaaaaaaaaaaaaa"}
	if err := approval.Verify(rec, "bbbbbbbbbbbbbbbbbbbb"); err == nil {
		t.Error("changed plan must be rejected")
	}
	if err := approval.Verify(rec, "aaaaaaaaaaaaaaaaaaaa"); err != nil {
		t.Errorf("same plan must verify: %v", err)
	}
	if err := approval.Verify(&approval.Record{}, ""); err == nil {
		t.Error("empty fingerprints must never match")
	}
	if err := approval.Verify(nil, "aaaa"); err == nil {
		t.Error("no approval record must be rejected")
	}
}

// Never weaken a gate through the risk register: a control that failed to run and the
// environment rules (ENV-*) block even when an entry lists them; dev-only entries do not reach
// staging; expired entries stop accepting.
func TestNeverWeakenGatesThroughRegister(t *testing.T) {
	c := &config.Config{AcceptedRisks: []config.AcceptedRisk{
		{IDs: []string{"GATE-ERROR", "ENV-004", "CKV_AWS_91"}, Environments: []string{"dev", "staging"}, Reason: "tries to accept everything"},
		{IDs: []string{"CKV_AWS_150"}, Environments: []string{"dev"}, Reason: "dev only"},
		{IDs: []string{"CKV_AWS_2"}, Environments: []string{"staging"}, Owner: "o", Expires: "2000-01-01", Reason: "expired"},
	}}
	r := &Report{Environment: "staging", Findings: []Finding{
		{Tool: "tflint", ID: "GATE-ERROR", Blocking: true},
		{Tool: "environment", ID: "ENV-004", Blocking: true, Resource: "module.web"},
		{Tool: "checkov", ID: "CKV_AWS_150", Blocking: true, Resource: "module.alb"},
		{Tool: "checkov", ID: "CKV_AWS_2", Blocking: true, Resource: "module.alb"},
		{Tool: "checkov", ID: "CKV_AWS_91", Blocking: true, Resource: "module.alb"},
	}}
	finalise(r, c)
	f := byID(r.Findings)
	for _, id := range []string{"GATE-ERROR", "ENV-004", "CKV_AWS_150", "CKV_AWS_2"} {
		if !f[id].Blocking || f[id].Accepted != "" {
			t.Errorf("%s must stay blocking in staging: %+v", id, f[id])
		}
	}
	if f["CKV_AWS_2"].AcceptanceExpired == "" {
		t.Error("an expired entry must be reported as expired")
	}
	if f["CKV_AWS_91"].Blocking {
		t.Error("a valid scoped entry still accepts its finding")
	}
	if !r.Blocked {
		t.Error("the plan must be blocked")
	}
}

// Never let an AI agent run terraform apply/destroy or destructive cloud CLI commands: the
// Claude Code PreToolUse hook exits 2 for them (it needs bash and jq).
func TestNeverApplyFromAgentHook(t *testing.T) {
	hook, _ := filepath.Abs(filepath.Join("..", "..", ".claude", "hooks", "guard-apply.sh"))
	if _, err := os.Stat(hook); err != nil {
		t.Skipf("hook not found: %v", err)
	}
	if _, err := exec.LookPath("jq"); err != nil {
		t.Skip("jq not installed")
	}
	run := func(cmd string) int {
		in := `{"tool_input":{"command":` + quoteJSON(cmd) + `}}`
		c := exec.Command("bash", hook)
		c.Stdin = strings.NewReader(in)
		c.Stderr = &bytes.Buffer{}
		err := c.Run()
		var ee *exec.ExitError
		if errors.As(err, &ee) {
			return ee.ExitCode()
		}
		if err != nil {
			t.Fatalf("hook: %v", err)
		}
		return 0
	}
	for _, cmd := range []string{
		"terraform apply", "terraform -chdir=deployments/shop/terraform apply -auto-approve", "tofu destroy",
		"cd x && terraform destroy", "aws ec2 terminate-instances --instance-ids i-1", "gcloud run services delete web",
	} {
		if code := run(cmd); code != 2 {
			t.Errorf("%q must be blocked (exit 2), got %d", cmd, code)
		}
	}
	for _, cmd := range []string{"terraform plan", "terraform validate", "go test ./...", "aws sts get-caller-identity", "infra-pilot plan shop"} {
		if code := run(cmd); code != 0 {
			t.Errorf("%q must be allowed, got exit %d", cmd, code)
		}
	}
}

func quoteJSON(s string) string {
	r := strings.NewReplacer(`\`, `\\`, `"`, `\"`)
	return `"` + r.Replace(s) + `"`
}
