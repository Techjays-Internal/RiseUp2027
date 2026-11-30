package pipeline

import (
	"bufio"
	"context"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"slices"
	"strconv"
	"strings"
	"syscall"
	"time"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/tf"
)

// Stopping an apply safely. The first stop request during `terraform apply` (Ctrl+C in line
// output, q twice in the full-screen UI) sends Terraform SIGINT through execx.Stopper: it
// finishes the operations in flight, writes the state and releases the lock. Only a second
// request (Ctrl+C again, Q in the UI) kills it. After a stopped deploy the engineer chooses to
// keep what was created or destroy it; runs without a human (no terminal, delegated) keep.

// Outcomes of a stopped apply.
const (
	OutcomeStoppedKept       = "stopped by user (resources kept)"
	OutcomeStoppedDestroy    = "stopped by user (destroy chosen)"
	OutcomeStoppedNothing    = "stopped by user (nothing created)"
	OutcomeStoppedDestroyRun = "destroy stopped by user"
)

// StopDecision is the engineer's choice after an apply was stopped.
type StopDecision string

const (
	StopKeep    StopDecision = "keep"
	StopDestroy StopDecision = "destroy"
)

// StopInfo describes a stopped apply: what it created before it stopped.
type StopInfo struct {
	App     string
	RunID   string
	RunKind string   // deploy | destroy
	Cloud   string   // e.g. "AWS" or "AWS (local emulator)"
	Created []string // addresses the plan creates that now exist in the state
	Planned int      // resources the plan creates (create or replace)
	InState []string // every resource address in the state now (a destroy removes all of them)
	Flags   string   // appended to suggested commands, e.g. " --aws"
}

// Question is the keep-or-destroy prompt.
func (i StopInfo) Question() string {
	return fmt.Sprintf("Apply stopped. %d of %d resources were created. Keep them, or destroy them? [keep / destroy] › ", len(i.Created), i.Planned)
}

// Earlier is how many resources in the state were not created by the stopped run.
func (i StopInfo) Earlier() int {
	n := 0
	for _, a := range i.InState {
		if !slices.Contains(i.Created, a) {
			n++
		}
	}
	return n
}

// StopRecord is kept in run.json for audit.
type StopRecord struct {
	Created  []string     `json:"created"`
	Planned  int          `json:"planned"`
	InState  int          `json:"in_state"`
	Decision StopDecision `json:"decision"`
	Method   string       `json:"method,omitempty"` // terminal | tui; "" when kept by default
	By       string       `json:"by,omitempty"`
	Note     string       `json:"note,omitempty"`
}

// DecideStopFunc asks the engineer on screen (full-screen UI) whether to keep or destroy what a
// stopped apply created. It must return StopDestroy only on an explicit, confirmed choice.
type DecideStopFunc func(ctx context.Context, info StopInfo) (StopDecision, error)

// StoppedError is returned by an apply that was stopped by the engineer. When Decision is
// StopDestroy the command layer runs the destroy flow with P.AfterStop set to it.
type StoppedError struct {
	Info     StopInfo
	Decision StopDecision
	Method   string // terminal | tui
	Approver string // who chose to destroy
}

func (e *StoppedError) Error() string {
	verb := "apply"
	if e.Info.RunKind == "destroy" {
		verb = "destroy"
	}
	switch e.Decision {
	case StopDestroy:
		return fmt.Sprintf("%s of run %s stopped by user: %d of %d resource(s) created; destroy chosen", verb, e.Info.RunID, len(e.Info.Created), e.Info.Planned)
	}
	return fmt.Sprintf("%s of run %s stopped by user: %d of %d resource(s) created and kept", verb, e.Info.RunID, len(e.Info.Created), e.Info.Planned)
}

// StopReference is the approval reference of a destroy chosen after stopping an apply.
func StopReference(runID string) string { return "chosen after interrupting apply of run " + runID }

// stopInput is the terminal the keep-or-destroy question is read from (replaced in tests).
var stopInput = func() (io.Reader, bool) { return os.Stdin, isTerminal(os.Stdin) }

// applyPlan runs terraform apply; with a Stopper in ctx the first stop request interrupts
// Terraform gracefully instead of killing it.
func (p *P) applyPlan(ctx context.Context, planBin string, log io.Writer) error {
	t := p.tf(log)
	st := execx.StopperFrom(ctx)
	if st == nil {
		return t.Apply(ctx, planBin)
	}
	soft, leave := st.Graceful(func() {
		hint := "Ctrl+C again to force-kill"
		if p.ApproveFunc != nil {
			hint = "Q to force-kill"
		}
		go func() { // the request comes from a signal handler or the UI loop: never block it
			p.say("\n  ■ stopping safely — letting Terraform finish in-flight changes… (%s)", hint)
			fmt.Fprintln(p.Out, "\n==> stop requested: terraform apply interrupted (SIGINT); waiting for in-flight operations")
			p.progressNote("apply", "stopping safely…")
		}()
	})
	defer leave()
	return t.ApplyInterruptible(ctx, planBin, soft)
}

// afterStop handles an apply that Terraform stopped after an interrupt: count what exists, ask
// keep or destroy (deploy runs with a human only), and record the outcome.
func (p *P) afterStop(ctx context.Context, s *spec.Spec, r *Run, rec *approval.Record) error {
	info := p.stopInfo(ctx, s, r)
	verb := "apply"
	if r.Kind == "destroy" {
		verb = "destroy"
	}
	r.end("apply", "stopped", fmt.Sprintf("%s stopped by user: %d of %d resource(s) created", verb, len(info.Created), info.Planned))
	fmt.Fprintf(p.Out, "    stopped: %d of %d planned resource(s) created; %d in state\n", len(info.Created), info.Planned, len(info.InState))
	if r.Kind == "destroy" {
		r.Outcome = OutcomeStoppedDestroyRun
		r.Stopped = &StopRecord{Planned: info.Planned, InState: len(info.InState), Decision: StopKeep, Note: "destroy stopped"}
		p.say("\n  Destroy stopped. %d resource(s) still exist. Finish later:  infra-pilot destroy %s%s", len(info.InState), p.App, info.Flags)
		return &StoppedError{Info: info, Decision: StopKeep}
	}
	if len(info.InState) == 0 {
		r.Outcome = OutcomeStoppedNothing
		r.Stopped = &StopRecord{Planned: info.Planned, Decision: StopKeep, Note: "nothing was created"}
		p.say("\n  Apply stopped before anything was created. Deploy again:  infra-pilot deploy %s%s", p.App, info.Flags)
		return &StoppedError{Info: info, Decision: StopKeep}
	}
	dec, method, why := p.decideStop(ctx, info, rec)
	r.Stopped = &StopRecord{Created: info.Created, Planned: info.Planned, InState: len(info.InState), Decision: dec, Method: method, Note: why}
	if dec == StopDestroy {
		by := approval.Approver()
		r.Stopped.By = by
		r.Outcome = OutcomeStoppedDestroy
		p.say("\n  Destroy chosen by %s: planning the removal of %s (it must only delete)…", by, p.App)
		return &StoppedError{Info: info, Decision: StopDestroy, Method: method, Approver: by}
	}
	r.Outcome = OutcomeStoppedKept
	p.say("%s", KeepNote(info, why))
	return &StoppedError{Info: info, Decision: StopKeep, Method: method}
}

// stopInfo counts the planned creations and what exists in the state now.
func (p *P) stopInfo(ctx context.Context, s *spec.Spec, r *Run) StopInfo {
	info := StopInfo{App: p.App, RunID: r.ID, RunKind: r.Kind, Cloud: p.cloudName(s)}
	if p.realAWS() && s.Target.Cloud == "aws" {
		info.Flags = " --aws"
	}
	var planned []string
	if r.Plan != nil {
		for _, c := range r.Plan.Changes {
			if slices.Contains(c.Actions, "create") {
				planned = append(planned, c.Address)
			}
		}
		info.Planned = max(len(planned), r.Plan.Create+r.Plan.Replace)
	}
	state, err := p.stateList(ctx)
	if err != nil {
		fmt.Fprintf(p.Out, "    could not read the state after the stop: %v\n", err)
	}
	for _, a := range state {
		if strings.HasPrefix(a, "data.") || strings.Contains(a, ".data.") {
			continue
		}
		info.InState = append(info.InState, a)
		if slices.Contains(planned, a) {
			info.Created = append(info.Created, a)
		}
	}
	return info
}

func (p *P) stateList(ctx context.Context) ([]string, error) {
	if p.StateListHook != nil {
		return p.StateListHook(ctx)
	}
	return p.tf(nil).StateList(ctx)
}

// decideStop asks keep or destroy. Without a human (delegated approval, no terminal, no
// screen) the resources are kept: infra-pilot never destroys on its own.
func (p *P) decideStop(ctx context.Context, info StopInfo, rec *approval.Record) (StopDecision, string, string) {
	if os.Getenv(approval.DelegatedEnv) != "" || (rec != nil && rec.Method == "delegated") {
		return StopKeep, "", "delegated run: nobody to ask, so the resources are kept (never destroyed automatically)"
	}
	if p.DecideStop != nil {
		d, err := p.DecideStop(ctx, info)
		if err != nil || d != StopDestroy {
			if err != nil {
				return StopKeep, approval.MethodTUI, "no decision (" + err.Error() + "): resources kept"
			}
			return StopKeep, approval.MethodTUI, ""
		}
		return StopDestroy, approval.MethodTUI, ""
	}
	in, tty := stopInput()
	if !tty {
		return StopKeep, "", "no interactive terminal: resources kept (never destroyed automatically)"
	}
	p.FlushPhases()
	fmt.Fprint(p.ui(), StopSummary(info))
	d, err := askStop(ctx, in, p.ui(), info)
	if err != nil {
		return StopKeep, approval.MethodTerminal, "no decision (" + err.Error() + "): resources kept"
	}
	return d, approval.MethodTerminal, ""
}

// StopSummary lists what the stopped apply created (shown above the question).
func StopSummary(info StopInfo) string {
	var b strings.Builder
	fmt.Fprintf(&b, "\n  Created before the stop (%d of %d, %s):\n", len(info.Created), info.Planned, info.Cloud)
	for i, a := range info.Created {
		if i == 12 {
			fmt.Fprintf(&b, "    … %d more\n", len(info.Created)-12)
			break
		}
		fmt.Fprintf(&b, "    • %s\n", a)
	}
	if n := info.Earlier(); n > 0 {
		fmt.Fprintf(&b, "  Destroy removes the whole deployment: all %d resource(s) in the state, including %d from earlier deploys.\n", len(info.InState), n)
	}
	return b.String()
}

// askStop reads the answer: "keep" keeps, only a typed "destroy" destroys; anything else asks
// again. End of input or a cancelled context keeps.
func askStop(ctx context.Context, in io.Reader, out io.Writer, info StopInfo) (StopDecision, error) {
	lines := make(chan string)
	errc := make(chan error, 1)
	go func() {
		br := bufio.NewReader(in)
		for {
			l, err := br.ReadString('\n')
			if err != nil && l == "" {
				errc <- err
				return
			}
			select {
			case lines <- l:
			case <-ctx.Done():
				return
			}
		}
	}()
	for try := 0; try < 5; try++ {
		fmt.Fprintf(out, "\n  %s", info.Question())
		select {
		case <-ctx.Done():
			fmt.Fprintln(out)
			return StopKeep, ctx.Err()
		case err := <-errc:
			fmt.Fprintln(out)
			return StopKeep, err
		case l := <-lines:
			switch strings.ToLower(strings.TrimSpace(l)) {
			case "keep", "k":
				return StopKeep, nil
			case "destroy":
				return StopDestroy, nil
			case "d":
				fmt.Fprint(out, "  type destroy in full to destroy them, or keep\n")
			default:
				fmt.Fprint(out, "  answer keep or destroy\n")
			}
		}
	}
	return StopKeep, errors.New("no valid answer")
}

// KeepNote says what was kept, that it costs money, and how to resume or remove it.
func KeepNote(info StopInfo, why string) string {
	var b strings.Builder
	b.WriteString("\n")
	if why != "" {
		fmt.Fprintf(&b, "  %s\n", why)
	}
	fmt.Fprintf(&b, "  Kept: %d of %d resource(s) created by run %s exist in %s", len(info.Created), info.Planned, info.RunID, info.Cloud)
	if n := info.Earlier(); n > 0 {
		fmt.Fprintf(&b, " (plus %d from earlier deploys)", n)
	}
	b.WriteString(".\n")
	for i, a := range info.Created {
		if i == 8 {
			fmt.Fprintf(&b, "    … %d more (terraform state list)\n", len(info.Created)-8)
			break
		}
		fmt.Fprintf(&b, "    • %s\n", a)
	}
	b.WriteString("  They keep running and may cost money until removed.\n")
	fmt.Fprintf(&b, "  Resume:  infra-pilot deploy %s%s\n", info.App, info.Flags)
	fmt.Fprintf(&b, "  Remove:  infra-pilot destroy %s%s\n", info.App, info.Flags)
	return b.String()
}

// afterStopApproval grants the destroy chosen after stopping an apply: same human, same method,
// bound to this destroy plan. The usual rules apply: never when blocked, and the plan must
// only delete.
func (p *P) afterStopApproval(r *Run, base approval.Record, blocked bool) (*approval.Record, error) {
	st := p.AfterStop
	if blocked {
		return nil, approval.ErrBlocked
	}
	if r.Kind != "destroy" {
		return nil, errors.New("a destroy chosen after a stop applies only to a destroy plan")
	}
	if r.Plan == nil || r.Plan.Create+r.Plan.Update+r.Plan.Replace > 0 {
		c, u, rp := 0, 0, 0
		if r.Plan != nil {
			c, u, rp = r.Plan.Create, r.Plan.Update, r.Plan.Replace
		}
		return nil, fmt.Errorf("destroy refused: the plan must only delete (it has %d create, %d update, %d replace)", c, u, rp)
	}
	rec := base
	rec.Approver = st.Approver
	if rec.Approver == "" {
		rec.Approver = approval.Approver()
	}
	rec.ApprovedAt = approvalNow()
	rec.Method = st.Method
	rec.Reference = StopReference(st.Info.RunID)
	rec.ViewsOpened = []string{"stopped-apply summary", "created resources"}
	return &rec, nil
}

// ---------------------------------------------------------------- stale state lock

// LockProbe answers the questions behind releasing a state lock (replaced in tests).
type LockProbe struct {
	Who  func() string                                   // this machine's lock holder name (user@host)
	Live func(ctx context.Context) (bool, string, error) // is an infra-pilot or terraform process of this app alive?
}

// releaseStaleLock force-unlocks a lock left by an interrupted infra-pilot run on this machine.
// It refuses when the holder is another user or machine, when a live infra-pilot or terraform
// process of this app may hold it, or when that cannot be checked.
func (p *P) releaseStaleLock(ctx context.Context, info tf.LockInfo, unlock func(context.Context, string) error) error {
	probe := p.lockProbe()
	who := probe.Who()
	if info.ID == "" {
		return errors.New("lock has no ID")
	}
	if info.Who == "" || info.Who != who {
		return fmt.Errorf("lock %s is held by %s, not by this machine (%s): not released; ask its owner or release it yourself", info.ID, orUnknown(info.Who), who)
	}
	live, detail, err := probe.Live(ctx)
	if err != nil {
		return fmt.Errorf("lock %s not released: cannot check for a running infra-pilot/terraform process (%v)", info.ID, err)
	}
	if live {
		return fmt.Errorf("lock %s not released: %s is still running", info.ID, detail)
	}
	fmt.Fprintf(p.Out, "\n==> releasing stale state lock %s (who %s, operation %s, created %s): no infra-pilot or terraform process of %s is alive\n", info.ID, info.Who, info.Operation, info.Created, p.App)
	if err := unlock(ctx, info.ID); err != nil {
		return fmt.Errorf("force-unlock %s: %w", info.ID, err)
	}
	p.say("  • released a stale state lock left by an interrupted run (ID %s, %s, %s, created %s)", info.ID, info.Who, info.Operation, info.Created)
	return nil
}

func orUnknown(s string) string {
	if s == "" {
		return "an unknown holder"
	}
	return s
}

// planWithLockRelease runs plan; when the state is locked by a stale lock of this machine's
// own interrupted run, it releases the lock and plans once more.
func (p *P) planWithLockRelease(ctx context.Context, t *tf.Runner, out string, destroy bool, varFiles ...string) error {
	err := t.Plan(ctx, out, destroy, varFiles...)
	var le *tf.LockError
	if !errors.As(err, &le) {
		return err
	}
	if rerr := p.releaseStaleLock(ctx, le.Info, t.ForceUnlock); rerr != nil {
		p.say("  • state is locked: %v", rerr)
		return fmt.Errorf("%w (%v)", err, rerr)
	}
	return t.Plan(ctx, out, destroy, varFiles...)
}

// approvalNow is the time of an approval record (a variable for tests).
var approvalNow = func() time.Time { return time.Now().UTC() }

// activeDir holds one empty file per infra-pilot process that is planning or applying this app
// (named by its PID). A stale state lock is released only when no such process is alive.
func (p *P) activeDir() string { return filepath.Join(p.RunsDir(), "active") }

// markActive records this process as running Terraform for the app; the returned function
// removes the mark.
func (p *P) markActive() func() {
	f := filepath.Join(p.activeDir(), strconv.Itoa(os.Getpid()))
	if err := os.MkdirAll(p.activeDir(), 0o755); err != nil {
		return func() {}
	}
	if _, err := os.Stat(f); err == nil { // already marked by an outer call (plan inside a run)
		return func() {}
	}
	if err := os.WriteFile(f, []byte(time.Now().UTC().Format(time.RFC3339)+"\n"), 0o644); err != nil {
		return func() {}
	}
	return func() { _ = os.Remove(f) }
}

func (p *P) lockProbe() LockProbe {
	if p.probe != nil {
		return *p.probe
	}
	return LockProbe{Who: tf.LocalWho, Live: p.liveProcess}
}

// liveProcess reports another live infra-pilot process of this app (its mark in activeDir) or a
// live terraform process working in the app's Terraform directory (an orphan of a killed run).
func (p *P) liveProcess(ctx context.Context) (bool, string, error) {
	entries, err := os.ReadDir(p.activeDir())
	if err != nil && !errors.Is(err, os.ErrNotExist) {
		return false, "", err
	}
	for _, e := range entries {
		pid, err := strconv.Atoi(e.Name())
		if err != nil || pid == os.Getpid() {
			continue
		}
		if processAlive(pid) {
			return true, fmt.Sprintf("infra-pilot (pid %d) for %s", pid, p.App), nil
		}
		_ = os.Remove(filepath.Join(p.activeDir(), e.Name())) // left by a killed run
	}
	bin := filepath.Base(p.Cfg.IaC.Binary)
	if bin == "" || bin == "." {
		bin = "terraform"
	}
	pid, err := processInDir(ctx, bin, p.TFDir())
	if err != nil {
		return false, "", err
	}
	if pid > 0 {
		return true, fmt.Sprintf("%s (pid %d) in %s", bin, pid, rel(p.Cfg.Root, p.TFDir())), nil
	}
	return false, "", nil
}

func processAlive(pid int) bool {
	err := syscall.Kill(pid, 0)
	return err == nil || errors.Is(err, syscall.EPERM)
}

// processInDir returns the PID of a process named bin whose working directory is dir (0: none),
// using lsof (macOS and Linux).
func processInDir(ctx context.Context, bin, dir string) (int, error) {
	res, err := execx.Run(ctx, execx.Cmd{Name: "lsof", Args: []string{"-a", "-d", "cwd", "-c", bin, "-Fpn"}, Timeout: 20 * time.Second})
	if err != nil && !(res.ExitCode == 1 && strings.TrimSpace(res.Stdout) == "") { // exit 1 and no output: no match
		return 0, fmt.Errorf("lsof: %w", err)
	}
	return parseLsofCwd(res.Stdout, dir), nil
}

// parseLsofCwd finds the PID whose cwd ("n" field) is dir in `lsof -Fpn` output.
func parseLsofCwd(out, dir string) int {
	want := canonical(dir)
	pid := 0
	sc := bufio.NewScanner(strings.NewReader(out))
	for sc.Scan() {
		l := sc.Text()
		switch {
		case strings.HasPrefix(l, "p"):
			pid, _ = strconv.Atoi(l[1:])
		case strings.HasPrefix(l, "n") && pid > 0:
			if canonical(l[1:]) == want {
				return pid
			}
		}
	}
	return 0
}

func canonical(p string) string {
	if r, err := filepath.EvalSymlinks(p); err == nil {
		p = r
	}
	return filepath.Clean(p)
}
