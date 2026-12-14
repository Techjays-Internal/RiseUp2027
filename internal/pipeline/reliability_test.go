package pipeline

import (
	"bytes"
	"context"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/spec"
)

// PERF-01: two runs started in the same second get their own directories.
func TestNewRunNeverSharesADirectory(t *testing.T) {
	p := newTestP(t)
	seen := map[string]bool{}
	for i := 0; i < 3; i++ {
		r, err := p.newRun("dev", "deploy")
		if err != nil {
			t.Fatal(err)
		}
		if seen[r.ID] {
			t.Fatalf("run ID %s reused", r.ID)
		}
		seen[r.ID] = true
		st, err := os.Stat(p.RunDir(r.ID))
		if err != nil || st.Mode().Perm() != 0o700 {
			t.Fatalf("run dir %s: %v %v", r.ID, st, err)
		}
	}
}

// PERF-02/03: run.json is complete and "latest" ends on the newest run when processes race.
func TestSaveLatestUnderConcurrency(t *testing.T) {
	p := newTestP(t)
	var runs []*Run
	for i := 0; i < 8; i++ {
		id := fmt.Sprintf("20260101T0000%02dZ", i)
		if err := os.MkdirAll(p.RunDir(id), 0o700); err != nil {
			t.Fatal(err)
		}
		runs = append(runs, &Run{ID: id, App: "shop", Outcome: "awaiting approval", start: map[string]time.Time{}})
	}
	var wg sync.WaitGroup
	for _, r := range runs {
		wg.Add(1)
		go func(r *Run) {
			defer wg.Done()
			q := New(p.Cfg, "shop", io.Discard) // a separate pipeline, like a second process
			if err := q.save(r); err != nil {
				t.Error(err)
			}
		}(r)
	}
	wg.Wait()
	b, err := os.ReadFile(filepath.Join(p.RunsDir(), "latest"))
	if err != nil || string(b) != "20260101T000007Z" {
		t.Fatalf("latest = %q (%v)", b, err)
	}
	for _, r := range runs {
		if _, err := p.LoadRun(r.ID); err != nil {
			t.Fatalf("run.json of %s: %v", r.ID, err)
		}
	}
}

// QUAL-01: no apply without the approval audit record.
func TestApplyRefusedWhenApprovalRecordCannotBeWritten(t *testing.T) {
	p := newTestP(t)
	p.Out, p.UI = io.Discard, io.Discard
	r, err := p.newRun("dev", "deploy")
	if err != nil {
		t.Fatal(err)
	}
	// A directory where approval.json should go makes the write fail.
	if err := os.Mkdir(filepath.Join(p.RunDir(r.ID), "approval.json"), 0o700); err != nil {
		t.Fatal(err)
	}
	s := &spec.Spec{App: "shop", Environment: "dev", Target: spec.Target{Cloud: "aws", Runtime: "static-site"}}
	rec := &approval.Record{RunID: r.ID, App: "shop", Approver: "nev", Method: approval.MethodTerminal}
	err = p.ApplyApproved(context.Background(), s, r, rec)
	if err == nil || !strings.Contains(err.Error(), "approval record could not be written") {
		t.Fatalf("want refusal, got %v", err)
	}
	if r.Outcome != "approval record not saved" {
		t.Fatalf("outcome %q", r.Outcome)
	}
}

// QUAL-02: a log that cannot be opened falls back to io.Discard with a warning.
func TestOpenRunLogFallsBackToDiscard(t *testing.T) {
	p := newTestP(t)
	var ui bytes.Buffer
	p.UI = &ui
	w := p.openRunLog(filepath.Join(t.TempDir(), "missing", "terraform.log"), os.O_CREATE|os.O_WRONLY)
	defer w.Close()
	if n, err := w.Write([]byte("x")); n != 1 || err != nil {
		t.Fatalf("write to fallback log: %d %v", n, err)
	}
	if !strings.Contains(ui.String(), "warning: could not open terraform.log") {
		t.Fatalf("no warning: %q", ui.String())
	}
}

// QUAL-03: a state write failure is reported, not ignored.
func TestSaveStateWarnsOnFailure(t *testing.T) {
	p := newTestP(t)
	var out bytes.Buffer
	p.Out, p.UI = &out, &out
	if err := os.MkdirAll(p.statePath(), 0o700); err != nil { // a directory in the way
		t.Fatal(err)
	}
	p.saveState(State{PlanRun: "x"})
	if !strings.Contains(out.String(), "warning: could not save") {
		t.Fatalf("no warning: %q", out.String())
	}
}

// PERF-02: state.json is written atomically and owner-only.
func TestSaveStateAtomic(t *testing.T) {
	p := newTestP(t)
	if err := os.MkdirAll(p.DeployDir(), 0o755); err != nil {
		t.Fatal(err)
	}
	p.saveState(State{PlanRun: "r1"})
	s, ok := p.loadState()
	if !ok || s.PlanRun != "r1" {
		t.Fatalf("state %+v %v", s, ok)
	}
	if st, _ := os.Stat(p.statePath()); st.Mode().Perm() != 0o600 {
		t.Fatalf("perm %v", st.Mode().Perm())
	}
}

// PERF-04: the retry backoffs return as soon as the context is cancelled.
func TestRetryBackoffHonoursContext(t *testing.T) {
	p := newTestP(t)
	dir := t.TempDir()
	write(t, filepath.Join(dir, "plan.json"), "{}")
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	start := time.Now()
	if err := p.retryDestroy(ctx, dir, io.Discard, errors.New("DependencyViolation")); !errors.Is(err, context.Canceled) {
		t.Fatalf("destroy retry: %v", err)
	}
	if err := p.retryApply(ctx, dir, io.Discard, errors.New("ThrottlingException")); !errors.Is(err, context.Canceled) {
		t.Fatalf("apply retry: %v", err)
	}
	if time.Since(start) > 5*time.Second {
		t.Fatalf("backoff ignored the context (%s)", time.Since(start))
	}
}
