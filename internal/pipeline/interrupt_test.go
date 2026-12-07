package pipeline

import (
	"context"
	"errors"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/tf"
)

// fakeTerraform stands in for the terraform binary: apply runs until SIGINT (or ignores it with
// FAKE_TF_STUBBORN), state list prints three resources and a data source, plan reports a held
// state lock until force-unlock was run.
const fakeTerraform = `#!/bin/sh
case "$1" in
apply)
  if [ -n "$FAKE_TF_STUBBORN" ]; then trap '' INT; else trap 'echo "Interrupt received."; echo "Stopping operation..."; exit 1' INT; fi
  echo "module.a.aws_s3_bucket.this: Creation complete after 1s"
  touch "$FAKE_TF_READY"
  while :; do sleep 0.05; done ;;
state)
  printf 'module.a.aws_s3_bucket.this\nmodule.b.aws_iam_role.this\nmodule.old.aws_kms_key.this\ndata.aws_caller_identity.current\n' ;;
plan)
  if [ -f "$FAKE_TF_UNLOCKED" ]; then exit 0; fi
  cat >&2 <<LOCK
Error: Error acquiring the state lock

Lock Info:
  ID:        lock-123
  Path:      state/shop/terraform.tfstate
  Operation: OperationTypeApply
  Who:       nev@laptop
  Version:   1.10.5
  Created:   2026-12-04 06:07:12 +0000 UTC
  Info:
LOCK
  exit 1 ;;
force-unlock)
  echo "$3" > "$FAKE_TF_UNLOCKED" ;;
esac
`

type stopFix struct {
	p     *P
	s     *spec.Spec
	r     *Run
	rec   *approval.Record
	ui    *syncBuf
	ready string
}

func newStopFix(t *testing.T) *stopFix {
	t.Helper()
	p := newTestP(t)
	p.Cfg.Targets.AWS.Emulator = true
	bin := filepath.Join(t.TempDir(), "terraform")
	if err := os.WriteFile(bin, []byte(fakeTerraform), 0o755); err != nil {
		t.Fatal(err)
	}
	p.Cfg.IaC.Binary, p.Cfg.IaC.Timeout = bin, time.Minute
	ready := filepath.Join(t.TempDir(), "ready")
	t.Setenv("FAKE_TF_READY", ready)
	t.Setenv("FAKE_TF_STUBBORN", "")
	t.Setenv(approval.DelegatedEnv, "")
	r, err := p.newRun("dev", "deploy")
	if err != nil {
		t.Fatal(err)
	}
	write(t, filepath.Join(p.RunDir(r.ID), "plan.bin"), "plan")
	write(t, filepath.Join(p.TFDir(), ".terraform.lock.hcl"), "# lock")
	fp, err := tf.Fingerprint(filepath.Join(p.RunDir(r.ID), "plan.bin"), filepath.Join(p.TFDir(), ".terraform.lock.hcl"))
	if err != nil {
		t.Fatal(err)
	}
	r.Fingerprint = fp
	r.Plan = &tf.Summary{Create: 3, Changes: []tf.Change{
		{Address: "module.a.aws_s3_bucket.this", Actions: []string{"create"}},
		{Address: "module.b.aws_iam_role.this", Actions: []string{"create"}},
		{Address: "module.c.aws_cloudfront_distribution.this", Actions: []string{"create"}},
	}}
	ui := &syncBuf{}
	p.UI, p.Out = ui, io.Discard
	s := &spec.Spec{App: "shop", Environment: "dev", Target: spec.Target{Cloud: "aws", Runtime: "static-site"}}
	rec := &approval.Record{RunID: r.ID, App: "shop", Fingerprint: fp, Approver: "nev", Method: approval.MethodTerminal}
	return &stopFix{p: p, s: s, r: r, rec: rec, ui: ui, ready: ready}
}

func setStopInput(t *testing.T, in string, tty bool) {
	old := stopInput
	stopInput = func() (io.Reader, bool) { return strings.NewReader(in), tty }
	t.Cleanup(func() { stopInput = old })
}

// apply runs ApplyApproved and makes `requests` stop requests once Terraform is applying.
func (f *stopFix) apply(t *testing.T, requests int) error {
	t.Helper()
	ctx, st := execx.NewStopper(context.Background())
	go func() {
		for i := 0; i < 500; i++ {
			if _, err := os.Stat(f.ready); err == nil {
				break
			}
			time.Sleep(10 * time.Millisecond)
		}
		for i := 0; i < requests; i++ {
			st.Request()
			time.Sleep(200 * time.Millisecond)
		}
	}()
	done := make(chan error, 1)
	go func() { done <- f.p.ApplyApproved(ctx, f.s, f.r, f.rec) }()
	select {
	case err := <-done:
		return err
	case <-time.After(20 * time.Second):
		t.Fatal("apply did not stop")
		return nil
	}
}

func stopped(t *testing.T, err error) *StoppedError {
	t.Helper()
	var se *StoppedError
	if !errors.As(err, &se) {
		t.Fatalf("want a StoppedError, got %v", err)
	}
	return se
}

func TestGracefulStopThenKeep(t *testing.T) {
	f := newStopFix(t)
	setStopInput(t, "maybe\nkeep\n", true)
	se := stopped(t, f.apply(t, 1))
	if se.Decision != StopKeep || se.Info.Planned != 3 || strings.Join(se.Info.Created, ",") != "module.a.aws_s3_bucket.this,module.b.aws_iam_role.this" ||
		len(se.Info.InState) != 3 || se.Info.Earlier() != 1 {
		t.Fatalf("stop info wrong: %+v", se)
	}
	if f.r.Outcome != OutcomeStoppedKept || f.r.Stopped == nil || f.r.Stopped.Decision != StopKeep || f.r.Stopped.Method != approval.MethodTerminal {
		t.Fatalf("run record wrong: %q %+v", f.r.Outcome, f.r.Stopped)
	}
	out := f.ui.String()
	for _, w := range []string{
		"stopping safely — letting Terraform finish in-flight changes… (Ctrl+C again to force-kill)",
		"Apply stopped. 2 of 3 resources were created. Keep them, or destroy them? [keep / destroy] ›",
		"answer keep or destroy",
		"including 1 from earlier deploys",
		"may cost money until removed",
		"Resume:  infra-pilot deploy shop",
		"Remove:  infra-pilot destroy shop",
	} {
		if !strings.Contains(out, w) {
			t.Errorf("output missing %q:\n%s", w, out)
		}
	}
	if st := f.r.Stages[len(f.r.Stages)-1]; st.Name != "apply" || st.Status != "stopped" {
		t.Errorf("apply stage must end as stopped: %+v", st)
	}
	box := ResultBox(f.p.Result(f.r, se), BoxOptions{})
	for _, w := range []string{"■ shop: apply stopped — 2 of 3 resource(s) created and kept", "may cost money", "Resume    infra-pilot deploy shop", "Remove    infra-pilot destroy shop"} {
		if !strings.Contains(box, w) {
			t.Errorf("result box missing %q:\n%s", w, box)
		}
	}
}

func TestGracefulStopThenDestroyInTerminal(t *testing.T) {
	f := newStopFix(t)
	setStopInput(t, "d\ndestroy\n", true)
	se := stopped(t, f.apply(t, 1))
	if se.Decision != StopDestroy || se.Method != approval.MethodTerminal || se.Approver == "" {
		t.Fatalf("a typed destroy must choose destroy: %+v", se)
	}
	if f.r.Outcome != OutcomeStoppedDestroy || !strings.Contains(f.ui.String(), "type destroy in full") {
		t.Fatalf("outcome %q; a bare d must not destroy:\n%s", f.r.Outcome, f.ui.String())
	}
}

func TestGracefulStopDecidedOnScreen(t *testing.T) {
	f := newStopFix(t)
	var seen StopInfo
	f.p.ApproveFunc = func(context.Context, ApprovalRequest) (bool, error) { return false, nil }
	f.p.DecideStop = func(_ context.Context, info StopInfo) (StopDecision, error) { seen = info; return StopDestroy, nil }
	se := stopped(t, f.apply(t, 1))
	if se.Decision != StopDestroy || se.Method != approval.MethodTUI || len(seen.Created) != 2 || seen.Planned != 3 {
		t.Fatalf("screen decision: %+v seen %+v", se, seen)
	}
	if !strings.Contains(f.ui.String(), "(Q to force-kill)") {
		t.Errorf("the UI hint names Q:\n%s", f.ui.String())
	}
}

func TestStopWithoutTerminalKeeps(t *testing.T) {
	f := newStopFix(t)
	setStopInput(t, "destroy\n", false) // even a "destroy" on a pipe is never read
	se := stopped(t, f.apply(t, 1))
	if se.Decision != StopKeep || f.r.Outcome != OutcomeStoppedKept || !strings.Contains(f.ui.String(), "no interactive terminal") {
		t.Fatalf("no terminal must keep: %+v %q\n%s", se, f.r.Outcome, f.ui.String())
	}
}

func TestStopDelegatedKeepsWithoutAsking(t *testing.T) {
	f := newStopFix(t)
	t.Setenv(approval.DelegatedEnv, "1")
	f.rec.Method = "delegated"
	f.p.DecideStop = func(context.Context, StopInfo) (StopDecision, error) {
		t.Error("a delegated run must not ask")
		return StopDestroy, nil
	}
	setStopInput(t, "destroy\n", true)
	se := stopped(t, f.apply(t, 1))
	if se.Decision != StopKeep || !strings.Contains(f.ui.String(), "never destroyed automatically") {
		t.Fatalf("delegated must keep: %+v\n%s", se, f.ui.String())
	}
}

func TestScreenDecisionCancelledKeeps(t *testing.T) {
	f := newStopFix(t)
	f.p.DecideStop = func(context.Context, StopInfo) (StopDecision, error) { return StopKeep, context.Canceled }
	se := stopped(t, f.apply(t, 1))
	if se.Decision != StopKeep || f.r.Outcome != OutcomeStoppedKept {
		t.Fatalf("no decision must keep: %+v", se)
	}
}

func TestSecondStopForceKills(t *testing.T) {
	f := newStopFix(t)
	t.Setenv("FAKE_TF_STUBBORN", "1") // terraform does not react to SIGINT
	setStopInput(t, "destroy\n", true)
	start := time.Now()
	err := f.apply(t, 2)
	var se *StoppedError
	if err == nil || errors.As(err, &se) || !errors.Is(err, execx.ErrTimeout) {
		t.Fatalf("a forced stop kills terraform (no keep/destroy question): %v", err)
	}
	if f.r.Outcome != "apply failed" || time.Since(start) > 15*time.Second {
		t.Fatalf("outcome %q after %s", f.r.Outcome, time.Since(start))
	}
}

func TestAskStopEndOfInputKeeps(t *testing.T) {
	var out strings.Builder
	d, err := askStop(context.Background(), strings.NewReader(""), &out, StopInfo{Planned: 2})
	if d != StopKeep || err == nil {
		t.Fatalf("EOF must keep: %v %v", d, err)
	}
}

// The destroy chosen after a stop is approved by that choice only for a delete-only, unblocked plan.
func TestDestroyAfterStopApproval(t *testing.T) {
	stoppedRun := &StoppedError{Info: StopInfo{RunID: "20261204T060630Z"}, Decision: StopDestroy, Method: approval.MethodTUI, Approver: "nev"}
	for _, c := range []struct {
		name    string
		plan    *tf.Summary
		blocked bool
		wantErr string
	}{
		{"delete only", &tf.Summary{Delete: 2}, false, ""},
		{"plan creates", &tf.Summary{Delete: 2, Create: 1}, false, "must only delete"},
		{"blocked", &tf.Summary{Delete: 2}, true, "blocking findings"},
	} {
		t.Run(c.name, func(t *testing.T) {
			p, s, r, _, applied := approvalFixture(t, c.blocked)
			r.Kind, r.Plan = "destroy", c.plan
			p.AfterStop = stoppedRun
			p.ApproveFunc = func(context.Context, ApprovalRequest) (bool, error) {
				t.Error("no second approval prompt")
				return false, nil
			}
			err := p.Finish(context.Background(), s, r, nil)
			if c.wantErr != "" {
				if err == nil || !strings.Contains(err.Error(), c.wantErr) || *applied != nil {
					t.Fatalf("want refusal %q, got %v (applied %v)", c.wantErr, err, *applied)
				}
				return
			}
			if err != nil {
				t.Fatal(err)
			}
			a := *applied
			if a == nil || a.Approver != "nev" || a.Method != approval.MethodTUI || a.Reference != "chosen after interrupting apply of run 20261204T060630Z" || a.Fingerprint != r.Fingerprint {
				t.Fatalf("approval record wrong: %+v", a)
			}
		})
	}
}

// ---------------------------------------------------------------- stale lock

func TestReleaseStaleLockRules(t *testing.T) {
	info := tf.LockInfo{ID: "lock-123", Who: "nev@laptop", Operation: "OperationTypeApply", Created: "2026-12-04"}
	for _, c := range []struct {
		name     string
		info     tf.LockInfo
		live     bool
		liveErr  error
		released bool
		want     string
	}{
		{"own stale lock", info, false, nil, true, ""},
		{"other machine", tf.LockInfo{ID: "lock-123", Who: "ana@build-host"}, false, nil, false, "not by this machine"},
		{"unknown holder", tf.LockInfo{ID: "lock-123"}, false, nil, false, "unknown holder"},
		{"live process", info, true, nil, false, "still running"},
		{"cannot check", info, false, errors.New("lsof missing"), false, "cannot check"},
	} {
		t.Run(c.name, func(t *testing.T) {
			p := newTestP(t)
			var ui syncBuf
			p.UI = &ui
			p.probe = &LockProbe{Who: func() string { return "nev@laptop" },
				Live: func(context.Context) (bool, string, error) { return c.live, "terraform (pid 42)", c.liveErr }}
			released := ""
			err := p.releaseStaleLock(context.Background(), c.info, func(_ context.Context, id string) error { released = id; return nil })
			if c.released != (released == "lock-123") || (c.want == "") != (err == nil) || (c.want != "" && !strings.Contains(err.Error(), c.want)) {
				t.Fatalf("released=%q err=%v", released, err)
			}
			if c.released && !strings.Contains(ui.String(), "released a stale state lock") {
				t.Errorf("a release must be logged:\n%s", ui.String())
			}
		})
	}
}

func TestPlanReleasesStaleLockAndRetries(t *testing.T) {
	f := newStopFix(t)
	unlocked := filepath.Join(t.TempDir(), "unlocked")
	t.Setenv("FAKE_TF_UNLOCKED", unlocked)
	f.p.probe = &LockProbe{Who: func() string { return "nev@laptop" }, Live: func(context.Context) (bool, string, error) { return false, "", nil }}
	if err := f.p.planWithLockRelease(context.Background(), f.p.tf(nil), filepath.Join(t.TempDir(), "plan.bin"), false); err != nil {
		t.Fatalf("plan must succeed after releasing the stale lock: %v", err)
	}
	if b, _ := os.ReadFile(unlocked); strings.TrimSpace(string(b)) != "lock-123" {
		t.Fatalf("force-unlock must get the lock ID, got %q", b)
	}
}

func TestPlanRefusesForeignLock(t *testing.T) {
	f := newStopFix(t)
	unlocked := filepath.Join(t.TempDir(), "unlocked")
	t.Setenv("FAKE_TF_UNLOCKED", unlocked)
	f.p.probe = &LockProbe{Who: func() string { return "someone@elsewhere" }, Live: func(context.Context) (bool, string, error) { return false, "", nil }}
	err := f.p.planWithLockRelease(context.Background(), f.p.tf(nil), filepath.Join(t.TempDir(), "plan.bin"), false)
	var le *tf.LockError
	if !errors.As(err, &le) || le.Info.ID != "lock-123" || le.Info.Who != "nev@laptop" {
		t.Fatalf("want the lock error, got %v", err)
	}
	if _, serr := os.Stat(unlocked); serr == nil {
		t.Fatal("a lock of another machine must never be released")
	}
}

func TestLiveProcessFromActiveMarks(t *testing.T) {
	p := newTestP(t)
	sleeper := exec.Command("sleep", "30")
	if err := sleeper.Start(); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = sleeper.Process.Kill(); _ = sleeper.Wait() })
	write(t, filepath.Join(p.activeDir(), strconv.Itoa(sleeper.Process.Pid)), "")
	live, detail, err := p.liveProcess(context.Background())
	if err != nil || !live || !strings.Contains(detail, "infra-pilot (pid") {
		t.Fatalf("a live infra-pilot mark must count: %v %q %v", live, detail, err)
	}
	done := p.markActive()
	if _, err := os.Stat(filepath.Join(p.activeDir(), strconv.Itoa(os.Getpid()))); err != nil {
		t.Fatal("markActive must write this process's mark")
	}
	done()
	if _, err := os.Stat(filepath.Join(p.activeDir(), strconv.Itoa(os.Getpid()))); err == nil {
		t.Fatal("the mark must be removed")
	}
}

func TestParseLsofCwd(t *testing.T) {
	dir := t.TempDir()
	out := "p101\nfcwd\nn/somewhere/else\np202\nfcwd\nn" + dir + "\n"
	if pid := parseLsofCwd(out, dir); pid != 202 {
		t.Fatalf("pid = %d, want 202", pid)
	}
	if pid := parseLsofCwd("p101\nfcwd\nn/x\n", dir); pid != 0 {
		t.Fatalf("no process in dir: got %d", pid)
	}
}
