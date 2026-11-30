package main

import (
	"context"
	"errors"
	"io"
	"os"
	"strings"
	"sync"
	"syscall"
	"testing"
	"time"

	"infra-pilot/internal/execx"
	"infra-pilot/internal/pipeline"
)

func TestUseArg(t *testing.T) {
	dir := t.TempDir()
	o := &opts{}
	o.useArg([]string{dir})
	if o.repo != dir || o.app != "" {
		t.Fatalf("a directory must set repo: %+v", o)
	}
	o = &opts{}
	o.useArg([]string{"cs-academy-v2"})
	if o.app != "cs-academy-v2" || o.repo != "" {
		t.Fatalf("a non-directory must set app: %+v", o)
	}
	o = &opts{app: "keep"}
	o.useArg([]string{"other"})
	if o.app != "keep" {
		t.Fatal("an explicit --app must win")
	}
}

func TestPRCommandsRequirePRMode(t *testing.T) {
	for _, args := range [][]string{{"watch", "--once"}, {"apply-pr", "1"}} {
		root := rootCmd()
		root.SetArgs(append(args, "--config", "../../infra-pilot.yaml"))
		root.SetOut(io.Discard)
		if err := root.Execute(); err == nil || !strings.Contains(err.Error(), "approval.mode is terminal") {
			t.Errorf("%v: want a pr-mode error, got %v", args, err)
		}
	}
}

type lockedBuf struct {
	mu sync.Mutex
	b  strings.Builder
}

func (l *lockedBuf) Write(p []byte) (int, error) {
	l.mu.Lock()
	defer l.mu.Unlock()
	return l.b.Write(p)
}
func (l *lockedBuf) String() string { l.mu.Lock(); defer l.mu.Unlock(); return l.b.String() }

func waitFor(t *testing.T, cond func() bool) {
	t.Helper()
	for i := 0; i < 300; i++ {
		if cond() {
			return
		}
		time.Sleep(10 * time.Millisecond)
	}
	t.Fatal("condition not reached")
}

// Ctrl+C during apply: the first stops Terraform safely, the second kills, a third exits.
func TestCtrlCDuringApply(t *testing.T) {
	ctx, st := execx.NewStopper(context.Background())
	soft, leave := st.Graceful(nil)
	defer leave()
	sigs := make(chan os.Signal)
	var out lockedBuf
	exited := make(chan struct{}, 1)
	go handleSignals(sigs, st, &out, func() { exited <- struct{}{} })

	sigs <- os.Interrupt
	waitFor(t, st.Stopping)
	select {
	case <-soft:
	default:
		t.Fatal("first Ctrl+C must interrupt Terraform")
	}
	if ctx.Err() != nil {
		t.Fatal("first Ctrl+C during apply must not kill")
	}
	sigs <- os.Interrupt
	waitFor(t, func() bool { return ctx.Err() != nil })
	waitFor(t, func() bool { return strings.Contains(out.String(), "forced stop: killing Terraform") })
	sigs <- os.Interrupt
	select {
	case <-exited:
	case <-time.After(3 * time.Second):
		t.Fatal("a further Ctrl+C after the cancel must exit")
	}
	close(sigs)
}

// Ctrl+C outside apply and SIGTERM stop at once, as before.
func TestCtrlCOutsideApplyAndSigterm(t *testing.T) {
	for _, sig := range []os.Signal{os.Interrupt, syscall.SIGTERM} {
		ctx, st := execx.NewStopper(context.Background())
		sigs := make(chan os.Signal)
		go handleSignals(sigs, st, &lockedBuf{}, func() {})
		sigs <- sig
		waitFor(t, func() bool { return ctx.Err() != nil })
		close(sigs)
	}
}

// Only a destroy decision runs the destroy flow; anything else passes through untouched.
func TestDestroyAfterStopPassesOtherErrors(t *testing.T) {
	for _, err := range []error{nil, errors.New("apply failed"), &pipeline.StoppedError{Decision: pipeline.StopKeep}} {
		if _, _, got, ok := destroyAfterStop(nil, &opts{}, nil, nil, err); ok || got != err {
			t.Fatalf("%v must pass through (ok=%v, got %v)", err, ok, got)
		}
	}
}
