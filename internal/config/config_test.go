package config

import (
	"path/filepath"
	"runtime"
	"testing"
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
