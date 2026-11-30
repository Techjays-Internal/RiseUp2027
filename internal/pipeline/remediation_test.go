package pipeline

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/config"
	"infra-pilot/internal/spec"
)

func actionP(t *testing.T, emulator bool, realApps ...string) (*P, *spec.Spec) {
	t.Helper()
	cfg := &config.Config{Root: t.TempDir()}
	cfg.Targets.AWS.Emulator = emulator
	cfg.Approval.DelegatedRealCloudApps = realApps
	return New(cfg, "shop", io.Discard), &spec.Spec{App: "shop", Environment: "dev", Target: spec.Target{Cloud: "aws", Runtime: "serverless-container"}}
}

func TestApproveActionDelegation(t *testing.T) {
	base := approval.Record{RunID: "triage-1", App: "shop", Fingerprint: strings.Repeat("a", 64)}
	t.Setenv(approval.DelegatedEnv, "shop|Neville authorised the demo runbooks")

	p, s := actionP(t, true)
	rec, err := p.ApproveAction(context.Background(), s, base, "summary\n", approval.VerbRunbook, nil)
	if err != nil || rec.Method != "delegated" || rec.Fingerprint != base.Fingerprint {
		t.Fatalf("emulator delegation: %+v %v", rec, err)
	}
	p, s = actionP(t, false)
	if _, err := p.ApproveAction(context.Background(), s, base, "", approval.VerbRunbook, nil); err == nil {
		t.Fatal("real cloud delegation without approval.delegated_real_cloud_apps must be refused")
	}
	p, s = actionP(t, false, "shop")
	if rec, err := p.ApproveAction(context.Background(), s, base, "", approval.VerbFault, nil); err != nil || rec.Method != "delegated" {
		t.Fatalf("opted-in real cloud: %+v %v", rec, err)
	}
}

func TestApproveActionHuman(t *testing.T) {
	base := approval.Record{RunID: "triage-1", App: "shop", Fingerprint: strings.Repeat("a", 64)}
	t.Setenv(approval.DelegatedEnv, "") // a delegation in the developer's shell must not leak in
	old := isTerminal
	t.Cleanup(func() { isTerminal = old })

	p, s := actionP(t, false)
	isTerminal = func(*os.File) bool { return false }
	if _, err := p.ApproveAction(context.Background(), s, base, "", approval.VerbRunbook, nil); !errors.Is(err, approval.ErrNoTTY) {
		t.Fatalf("no terminal must refuse: %v", err)
	}

	isTerminal = func(*os.File) bool { return true }
	var seen ApprovalRequest
	p.ApproveFunc = func(_ context.Context, r ApprovalRequest) (bool, error) { seen = r; return true, nil }
	rec, err := p.ApproveAction(context.Background(), s, base, "the summary", approval.VerbRunbook, nil)
	if err != nil || rec.Method != approval.MethodTUI || seen.Verb != approval.VerbRunbook || seen.Summary != "the summary" {
		t.Fatalf("tui approval: %+v %v %+v", rec, err, seen)
	}
	p.ApproveFunc = func(context.Context, ApprovalRequest) (bool, error) { return false, nil }
	if _, err := p.ApproveAction(context.Background(), s, base, "", approval.VerbRunbook, nil); !errors.Is(err, approval.ErrDeclined) {
		t.Fatalf("rejected on screen must decline: %v", err)
	}
}

func TestLastDeploySkipsTriageAndUnapprovedRuns(t *testing.T) {
	p, _ := actionP(t, true)
	write := func(id string, r *Run) {
		_ = os.MkdirAll(p.RunDir(id), 0o755)
		if r != nil {
			b, _ := json.Marshal(r)
			_ = os.WriteFile(filepath.Join(p.RunDir(id), "run.json"), b, 0o644)
		}
	}
	at := time.Date(2026, 12, 3, 9, 0, 0, 0, time.UTC)
	write("20261203T090000Z", &Run{ID: "20261203T090000Z", Kind: "deploy", Outcome: "deployed and healthy",
		Approval: &approval.Record{Approver: "Neville", Method: "terminal", ApprovedAt: at}})
	write("20261203T100000Z", &Run{ID: "20261203T100000Z", Kind: "deploy", Outcome: "awaiting approval"})
	write("triage-20261203T110000Z", nil)
	got := p.LastDeploy(at.Add(2 * time.Hour))
	if !strings.Contains(got, "run 20261203T090000Z") || !strings.Contains(got, "approved by Neville") || !strings.Contains(got, "2h0m0s ago") {
		t.Fatalf("LastDeploy = %q", got)
	}
}
