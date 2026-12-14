package pipeline

import (
	"context"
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

func answerFile(t *testing.T, s string) *os.File {
	t.Helper()
	f, err := os.Create(filepath.Join(t.TempDir(), "stdin"))
	if err != nil {
		t.Fatal(err)
	}
	if _, err := f.WriteString(s); err != nil {
		t.Fatal(err)
	}
	if _, err := f.Seek(0, 0); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { f.Close() })
	return f
}

// With the shipped configurations (no delegation grant, auto-approval off) and no delegation
// variable, no action is approved without a typed "yes" at a real terminal.
func TestShippedConfigsNeedTypedYes(t *testing.T) {
	old := isTerminal
	t.Cleanup(func() { isTerminal = old })
	base := approval.Record{RunID: "triage-1", App: "shop", Fingerprint: strings.Repeat("a", 64)}
	for _, name := range []string{"infra-pilot.yaml", "infra-pilot.aws.yaml"} {
		cfg, err := config.Load(filepath.Join("..", "..", name))
		if err != nil {
			t.Fatalf("%s: %v", name, err)
		}
		if len(cfg.Approval.Delegations) != 0 || cfg.Runbooks.AutoApproveSafeInDev || len(cfg.Approval.DelegatedRealCloudApps) != 0 {
			t.Fatalf("%s must ship without delegation or auto-approval", name)
		}
		p := New(cfg, "shop", io.Discard)
		s := &spec.Spec{App: "shop", Environment: "dev", Target: spec.Target{Cloud: "aws", Runtime: "serverless-container"}}
		t.Setenv(approval.DelegatedEnv, "")
		for _, verb := range []string{approval.VerbRunbook, approval.VerbFault} {
			isTerminal = func(*os.File) bool { return false }
			if _, err := p.ApproveAction(context.Background(), s, base, "", verb, answerFile(t, "yes\n")); !errors.Is(err, approval.ErrNoTTY) {
				t.Errorf("%s %s: no terminal must refuse, got %v", name, verb, err)
			}
			isTerminal = func(*os.File) bool { return true }
			if _, err := p.ApproveAction(context.Background(), s, base, "", verb, answerFile(t, "y\n")); !errors.Is(err, approval.ErrDeclined) {
				t.Errorf("%s %s: anything but yes must decline, got %v", name, verb, err)
			}
			rec, err := p.ApproveAction(context.Background(), s, base, "", verb, answerFile(t, "yes\n"))
			if err != nil || rec.Method != approval.MethodTerminal || !approval.IsHuman(rec) {
				t.Errorf("%s %s: typed yes must approve as a human: %+v %v", name, verb, rec, err)
			}
		}
		// Every target (emulator included): the variable alone (valid format, expiry) approves
		// nothing without a grant.
		t.Setenv(approval.DelegatedEnv, "shop|"+time.Now().Add(time.Hour).UTC().Format(time.RFC3339)+"|test")
		if rec, err := p.ApproveAction(context.Background(), s, base, "", approval.VerbRunbook, answerFile(t, "yes\n")); err == nil {
			t.Errorf("%s: the delegation variable without a grant must be refused, got %+v", name, rec)
		}
	}
}
