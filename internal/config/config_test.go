package config

import (
	"path/filepath"
	"runtime"
	"strings"
	"testing"
	"time"

	"infra-pilot/internal/approval"
)

func TestProjectConfigLoadsAndRegisterIsScoped(t *testing.T) {
	_, file, _, _ := runtime.Caller(0)
	c, err := Load(filepath.Join(filepath.Dir(file), "..", "..", FileName))
	if err != nil {
		t.Fatal(err)
	}
	if c.Accepted("CKV_AWS_293", "dev") == "" {
		t.Error("deletion protection should be accepted in dev")
	}
	if c.Accepted("CKV_AWS_293", "prod") != "" {
		t.Error("deletion protection must NOT be accepted in prod")
	}
	if c.Accepted("CKV_AWS_999", "dev") != "" {
		t.Error("unknown finding must not be accepted")
	}
}

func TestRegisterEntriesNeedReasons(t *testing.T) {
	c := &Config{LLM: LLM{Provider: "claude-code"}, AcceptedRisks: []AcceptedRisk{{IDs: []string{"X"}, Environments: []string{"dev"}}}}
	if err := c.validate(); err == nil {
		t.Fatal("an accepted risk without a reason must be rejected")
	}
}

func TestApprovalDefaultsAndValidation(t *testing.T) {
	c := &Config{LLM: LLM{Provider: "claude-code"}}
	c.defaults()
	if c.Approval.Mode != "terminal" || c.Approval.GitHub.BaseBranch != "main" || c.Approval.GitHub.RequiredApprovals != 1 {
		t.Fatalf("bad defaults: %+v", c.Approval)
	}
	if err := c.validate(); err != nil {
		t.Fatalf("terminal mode must validate: %v", err)
	}
	c.Approval.Mode = "pr"
	if c.validate() == nil {
		t.Fatal("pr mode without repo must fail")
	}
	c.Approval.GitHub.Repo = "acme/deployments"
	if c.validate() == nil {
		t.Fatal("pr mode without approvers must fail")
	}
	c.Approval.GitHub.Approvers = []string{"alice"}
	if err := c.validate(); err != nil {
		t.Fatalf("valid pr config rejected: %v", err)
	}
	c.Approval.GitHub.RequiredApprovals = 2
	if c.validate() == nil {
		t.Fatal("2 approvals from 1 approver must fail")
	}
	c.Approval.GitHub.Approvers = []string{"alice", "acme/platform"}
	if err := c.validate(); err != nil {
		t.Fatalf("a team can supply extra approvers: %v", err)
	}
	c.Approval.Mode = "slack"
	if c.validate() == nil {
		t.Fatal("unknown mode must fail")
	}
	c.Approval.GitHub.ExcludeApps = []string{"internal"}
	if !c.Excluded("internal") || c.Excluded("shop") {
		t.Fatal("exclude list wrong")
	}
}

// M-12: the old unscoped, unexpiring opt-in list is refused; grants must be scoped and expiring.
func TestDelegationConfig(t *testing.T) {
	c := &Config{LLM: LLM{Provider: "claude-code"}}
	c.defaults()
	c.Approval.DelegatedRealCloudApps = []string{"shop"}
	if err := c.validate(); err == nil || !strings.Contains(err.Error(), "approval.delegations") {
		t.Fatalf("delegated_real_cloud_apps must be refused: %v", err)
	}
	c.Approval.DelegatedRealCloudApps = nil
	g := approval.Grant{ID: "g", Apps: []string{"shop"}, Environments: []string{"dev"}, Actions: []string{"apply"},
		Delegator: "engineer", Reason: "live test", GrantedAt: time.Now(), ExpiresAt: time.Now().Add(time.Hour)}
	c.Approval.Delegations = []approval.Grant{g}
	if err := c.validate(); err != nil {
		t.Fatalf("a scoped, expiring grant must validate: %v", err)
	}
	g.ExpiresAt = time.Time{}
	c.Approval.Delegations = []approval.Grant{g}
	if err := c.validate(); err == nil {
		t.Fatal("a grant without expires_at must be refused")
	}
	g.ExpiresAt, g.Environments = time.Now().Add(time.Hour), []string{"prod"}
	c.Approval.Delegations = []approval.Grant{g}
	if err := c.validate(); err == nil {
		t.Fatal("a prod grant must be refused")
	}
}

// runbooks.execute_profile: optional, validated, and only changes AWS_PROFILE of the env used to
// execute an approved runbook.
func TestRunbookExecuteProfile(t *testing.T) {
	c := &Config{LLM: LLM{Provider: "claude-code"}}
	c.defaults()
	c.Targets.AWS.Profile = "triage-read"
	read := []string{"AWS_REGION=us-east-1", "AWS_PROFILE=triage-read", "TF_VAR_region=us-east-1"}
	if c.RunbookExecuteEnv(read) != nil {
		t.Fatal("no execute_profile: the read env must be used unchanged (nil)")
	}
	for _, bad := range []string{"triage-read", "-rf", "a b", "x;y", "$(id)", strings.Repeat("p", 65)} {
		c.Runbooks.ExecuteProfile = bad
		if c.validate() == nil {
			t.Errorf("execute_profile %q must be refused", bad)
		}
	}
	c.Runbooks.ExecuteProfile = "triage-runbook"
	if err := c.validate(); err != nil {
		t.Fatalf("valid execute_profile rejected: %v", err)
	}
	got := c.RunbookExecuteEnv(read)
	want := []string{"AWS_REGION=us-east-1", "TF_VAR_region=us-east-1", "AWS_PROFILE=triage-runbook"}
	if strings.Join(got, ",") != strings.Join(want, ",") {
		t.Fatalf("execute env = %v, want %v", got, want)
	}
	if read[1] != "AWS_PROFILE=triage-read" {
		t.Fatal("the read env must not be modified")
	}
	c.Targets.AWS.Emulator = true
	if c.RunbookExecuteEnv(read) != nil {
		t.Fatal("the emulator has no profiles: execute_profile is ignored")
	}
}
