package pipeline

import (
	"context"
	"errors"
	"io"
	"os"
	"strings"
	"testing"

	"infra-pilot/internal/approval"
)

// Tests have no controlling terminal: the isTerminal fakes decide whether the input counts as
// one, and the answer is then read from the given file (not as an *os.File, so that
// approval.ConfirmPrompt does not look for a terminal again).
func init() {
	ttyInput = func(in *os.File) (io.ReadCloser, error) {
		if in == nil {
			return io.NopCloser(strings.NewReader("")), nil
		}
		return io.NopCloser(in), nil
	}
}

// Review 16 Dec 2026: stdin that is a terminal but not the process's controlling terminal (or
// whose controlling terminal cannot be opened) cannot approve: the typed yes is read from the
// controlling terminal only.
func TestApprovalRefusedWhenStdinIsNotTheControllingTerminal(t *testing.T) {
	oldTerm, oldTTY := isTerminal, ttyInput
	t.Cleanup(func() { isTerminal, ttyInput = oldTerm, oldTTY })
	t.Setenv(approval.DelegatedEnv, "")
	isTerminal = func(*os.File) bool { return true }
	ttyInput = func(*os.File) (io.ReadCloser, error) { return nil, approval.ErrNoTTY }
	p, s := actionP(t, false)
	base := approval.Record{RunID: "triage-1", App: "shop", Fingerprint: strings.Repeat("a", 64)}
	for _, verb := range []string{approval.VerbRunbook, approval.VerbFault} {
		if rec, err := p.ApproveAction(context.Background(), s, base, "", verb, answerFile(t, "yes\n")); !errors.Is(err, approval.ErrNoTTY) {
			t.Errorf("%s: yes from a non-controlling terminal must be refused, got %+v %v", verb, rec, err)
		}
	}
	p.ApproveFunc = func(context.Context, ApprovalRequest) (bool, error) { return true, nil }
	if rec, err := p.ApproveAction(context.Background(), s, base, "", approval.VerbRunbook, answerFile(t, "yes\n")); !errors.Is(err, approval.ErrNoTTY) {
		t.Errorf("full-screen approval without the controlling terminal must be refused, got %+v %v", rec, err)
	}
}
