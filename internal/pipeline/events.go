package pipeline

import (
	"context"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"time"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/health"
	"infra-pilot/internal/report"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/term"
	"infra-pilot/internal/tf"
)

// Structured progress for front ends other than the CLI (infra-pilot ui). Both hooks are
// optional: when P.Events and P.ApproveFunc are nil nothing is emitted and the CLI output is
// unchanged. The concise text lines keep going to P.UI either way.

// EventKind says what happened.
type EventKind string

const (
	EventRunStarted EventKind = "run-started" // a new run record was created (RunID, RunKind)
	EventStageBegin EventKind = "stage-begin" // Stage.Name started
	EventStageEnd   EventKind = "stage-end"   // Stage finished (status, detail, duration)
	EventFixRound   EventKind = "fix-round"   // a self-healing round started (Round, Max, Detail)
	EventResult     EventKind = "result"      // approval+apply+verify finished, or preparation failed (Result)
	EventProgress   EventKind = "progress"    // progress of a running stage (Stage.Name, Detail e.g. "12/40 resources")
)

// Event is one progress notification. Events may be emitted from several goroutines at once
// (generate and build run concurrently), so the receiver must be safe for concurrent use.
type Event struct {
	Kind    EventKind
	App     string
	RunID   string
	RunKind string // deploy | destroy
	Stage   Stage
	Round   int
	Max     int
	Detail  string
	Result  *Result
}

// Result is a copy of the outcome of a run: the receiver may keep it while the pipeline
// continues (a self-healing round mutates and replaces the run).
type Result struct {
	App       string
	RunID     string
	RunKind   string
	Outcome   string
	Failed    string // "stage: detail" of the step that failed or blocked ("" when none)
	Cost      string // e.g. "~$3.85/day · $117.07/month (built-in estimate)"; destroy: "stops ~…" ("" when unknown)
	Health    []health.Check
	Live      []string // current public URLs when nothing was deployed (no-change run)
	RunDir    string
	Review    string // review.html (or "" when not written)
	Diagnosis string // diagnosis.md (or "" when there is none)
	Err       string
	Stopped   *StopRecord // the apply was stopped by the engineer (nil otherwise)
}

// Endpoints returns the URLs of the healthy checks, then the live URLs of a no-change run, in
// order, without duplicates.
func (r *Result) Endpoints() []string {
	var out []string
	seen := map[string]bool{}
	add := func(u string) {
		if u != "" && !seen[u] {
			seen[u] = true
			out = append(out, u)
		}
	}
	for _, c := range r.Health {
		if c.OK && !c.Skipped {
			add(c.URL)
		}
	}
	for _, u := range r.Live {
		add(u)
	}
	return out
}

// ApprovalRequest is what a human sees on the approval screen: the same facts as the terminal
// approval summary, as data.
type ApprovalRequest struct {
	App             string
	RunID           string
	Environment     string
	Target          string // cloud/runtime
	Verb            string // apply | destroy
	ReviewPath      string
	Plan            tf.Summary
	HasPlan         bool
	Blocking        int
	Accepted        int
	Verified        int // plan-verified scanner false positives
	Advisory        int
	Blocked         bool
	Risk            string
	Recommend       string
	Concerns        []string // issue text of the top concerns, most severe first
	ConcernSeverity []string // severity of each concern
	Cost            string   // CostText: "~$3.85/day · $117.07/month (built-in estimate) — top: …" ("" when unknown)
	Question        string   // the approval question, e.g. "Approve and deploy to AWS? [yes / no] ›" ("" for runbooks)
	Reason          string   // why a self-healing fix round needs a human ("" otherwise)
	Summary         string   // the terminal approval summary text (for logs)
}

// ApproveFunc asks a human to approve. It must return true only on an explicit approval and
// may block until the human decides; ctx is cancelled when the command is interrupted.
type ApproveFunc func(ctx context.Context, req ApprovalRequest) (bool, error)

func (p *P) emit(e Event) {
	p.traceEvent(e)
	if p.Events == nil {
		return
	}
	if e.App == "" {
		e.App = p.App
	}
	p.Events(e)
}

// Emit lets the command layer report progress it owns (self-healing rounds) on the same hook.
func (p *P) Emit(e Event) { p.emit(e) }

// stageBegin is called when a stage starts.
func (p *P) stageBegin(name string) {
	if g := p.prog(); g != nil {
		g.begin(name)
	}
	p.emit(Event{Kind: EventStageBegin, Stage: Stage{Name: name}})
}

// Checks counts the health and route checks that ran (skipped ones excluded) and those that passed.
func (r *Result) Checks() (passed, total int) {
	for _, c := range r.Health {
		if c.Skipped {
			continue
		}
		total++
		if c.OK {
			passed++
		}
	}
	return passed, total
}

// hooks connects a run record to this pipeline's output (runs loaded from disk have none).
func (p *P) hooks(r *Run) {
	if r.onEnd == nil {
		r.onEnd = p.stageLine
	}
	if r.onBegin == nil {
		r.onBegin = p.stageBegin
	}
	if r.start == nil {
		r.start = map[string]time.Time{}
	}
}

// emitResult reports the outcome of run r (err is the error the command will return).
func (p *P) emitResult(r *Run, err error) {
	if p.Events == nil || r == nil {
		return
	}
	res := p.Result(r, err)
	p.emit(Event{Kind: EventResult, RunID: r.ID, RunKind: r.Kind, Result: res})
}

// Result is a copy of the outcome of run r (err is the error the command returns).
func (p *P) Result(r *Run, err error) *Result {
	res := &Result{App: p.App, RunID: r.ID, RunKind: r.Kind, Outcome: r.Outcome, Health: append([]health.Check(nil), r.Health...),
		Live: append([]string(nil), r.Live...), RunDir: p.RunDir(r.ID)}
	if r.Stopped != nil {
		st := *r.Stopped
		st.Created = append([]string(nil), st.Created...)
		res.Stopped = &st
	}
	switch {
	case r.Cost != nil:
		res.Cost = r.Cost.Summary()
	case r.Gates != nil:
		if c := DailyCost(r.Gates.MonthlyCost); c != "" {
			res.Cost = c + " (infracost estimate)"
		}
	}
	r.mu.Lock()
	for i := len(r.Stages) - 1; i >= 0; i-- {
		if st := r.Stages[i]; st.Status == "failed" || st.Status == "blocked" || st.Status == "still-blocked" {
			res.Failed = st.Name + ": " + firstLine(st.Detail)
			break
		}
	}
	r.mu.Unlock()
	if f := p.ReportPath(r.ID); fileExists(f) {
		res.Review = f
	}
	if f := filepath.Join(p.RunDir(r.ID), "diagnosis.md"); fileExists(f) {
		res.Diagnosis = f
	}
	if err != nil {
		res.Err = err.Error()
	}
	return res
}

// approvalRequest builds the data behind the approval screen.
func (p *P) approvalRequest(r *Run, s *spec.Spec, verb, reason string) ApprovalRequest {
	req := ApprovalRequest{App: p.App, RunID: r.ID, Environment: s.Environment, Target: DescribeTarget(s.Target.Cloud, s.Target.Runtime),
		Verb: verb, ReviewPath: p.ReportPath(r.ID), Reason: reason, Summary: p.approvalSummary(r, s)}
	if r.Plan != nil {
		req.Plan, req.HasPlan = *r.Plan, true
	}
	if r.Gates != nil {
		req.Blocking, req.Accepted, req.Advisory = r.Gates.Counts()
		req.Verified = r.Gates.VerifiedCount()
		req.Blocked = r.Gates.Blocked
	}
	if r.Review != nil {
		req.Risk, req.Recommend = r.Review.RiskLevel, Recommendation(r.Review.Recommendation)
		for _, c := range report.Concerns(p.ReportInput(r, s), 3) {
			req.Concerns = append(req.Concerns, c.Issue)
			req.ConcernSeverity = append(req.ConcernSeverity, c.Severity)
		}
	}
	req.Cost = CostText(r)
	req.Question = term.Strip(p.approvalPrompt(s, verb))
	return req
}

// isTerminal reports whether approval input is an interactive terminal (replaced in tests,
// which have none).
var isTerminal = approval.IsTerminal

// ttyInput opens the controlling terminal when in is that terminal (approval.TTYInput; replaced
// in tests, which have none).
var ttyInput = approval.TTYInput

// approvalInput returns where a typed approval is read from and whether that is an interactive
// terminal: the process's controlling terminal, opened directly, and only when in (stdin) is that
// same terminal. Piped or redirected input, or another terminal device, is not interactive.
func approvalInput(in *os.File) (io.Reader, bool, func()) {
	if !isTerminal(in) {
		return in, false, func() {}
	}
	tty, err := ttyInput(in)
	if err != nil {
		return in, false, func() {}
	}
	return tty, true, func() { _ = tty.Close() }
}

// interactiveInput is approvalInput for the full-screen approval, which reads its own input.
func interactiveInput(in *os.File) bool {
	_, ok, done := approvalInput(in)
	done()
	return ok
}

// BoxOptions are the parts of the result box that the caller knows.
type BoxOptions struct {
	Elapsed time.Duration // total time of the command (0: not shown)
	Log     string        // last.log of the command ("" when none)
	Flags   string        // appended to suggested commands, e.g. " --aws"
	Style   term.Style
}

// ResultBox is the closing summary of a deploy, apply or destroy, framed with thin rules like
// the approval card (no right border, so long links stay intact and clickable). On success it
// shows the live URLs, checks passed, total time, the rough cost per day (when known) and the
// command that removes the deployment; on failure what failed, the diagnosis and log links and
// the next command to run.
func ResultBox(res *Result, o BoxOptions) string {
	st := o.Style
	var b strings.Builder
	rule := "  " + st.Dim(term.Rule(cardWidth))
	line := func(label, value string) {
		if value != "" {
			fmt.Fprintf(&b, "  %s %s\n", st.Dim(fmt.Sprintf("%-9s", label)), value)
		}
	}
	cmd := func(c string) string {
		if c == "show" {
			return st.Cyan("infra-pilot show "+res.App+o.Flags+" --open") + "  " + st.Dim("(what blocks it)")
		}
		return st.Cyan("infra-pilot " + c + " " + res.App + o.Flags)
	}
	elapsed := ""
	if o.Elapsed > 0 {
		elapsed = fmtDur(o.Elapsed)
	}
	passed, total := res.Checks()
	checks := ""
	if total > 0 {
		checks = fmt.Sprintf("%d/%d passed", passed, total)
		if passed < total {
			checks = st.Red(checks)
		}
	}

	b.WriteString(rule + "\n")
	ok := res.Err == "" && (res.Outcome == "deployed and healthy" || res.Outcome == "destroyed" || res.Outcome == "cluster ready" ||
		res.Outcome == OutcomeUpToDate || res.Outcome == OutcomeNothingToDestroy)
	switch {
	case ok && res.Outcome == OutcomeNothingToDestroy:
		fmt.Fprintf(&b, "  %s %s\n%s\n", st.Green("✓"), st.Bold(res.App+": nothing to destroy"), rule)
		line("Changes", "none (no deployed resources; no approval needed)")
		line("Time", elapsed)
		line("Deploy", cmd("deploy"))
	case ok && res.RunKind == "destroy":
		fmt.Fprintf(&b, "  %s %s\n%s\n", st.Green("✓"), st.Bold(res.App+" destroyed"), rule)
		line("Time", elapsed)
		line("Saving", res.Cost)
		line("Redeploy", cmd("deploy"))
	case ok:
		if res.Outcome == OutcomeUpToDate {
			fmt.Fprintf(&b, "  %s %s\n%s\n", st.Green("✓"), st.Bold(res.App+" already up to date — nothing to deploy"), rule)
			line("Changes", "none (infrastructure already matches; no approval needed)")
		} else {
			fmt.Fprintf(&b, "  %s %s\n%s\n", st.Green("✓"), st.Bold(res.App+" "+res.Outcome), rule)
		}
		eps := res.Endpoints()
		for i, u := range eps {
			if i == 3 {
				line("", st.Dim(fmt.Sprintf("+%d more (infra-pilot open %s)", len(eps)-3, res.App)))
				break
			}
			label := ""
			if i == 0 {
				label = "Live"
			}
			line(label, u)
		}
		line("Checks", checks)
		line("Time", elapsed)
		if res.Cost != "" {
			line("Cost", res.Cost+" "+st.Dim("while running"))
		}
		line("Remove", cmd("destroy"))
	case res.Stopped != nil && res.Stopped.Decision == StopKeep:
		sp := res.Stopped
		head := fmt.Sprintf("%s: apply stopped — %d of %d resource(s) created and kept", res.App, len(sp.Created), sp.Planned)
		switch {
		case res.RunKind == "destroy":
			head = fmt.Sprintf("%s: destroy stopped — %d resource(s) still exist", res.App, sp.InState)
		case sp.InState == 0:
			head = res.App + ": apply stopped — nothing was created"
		}
		fmt.Fprintf(&b, "  %s %s\n%s\n", st.Yellow("■"), st.Bold(head), rule)
		if sp.InState > 0 {
			line("Kept", fmt.Sprintf("%d resource(s) in the state; they may cost money until removed", sp.InState))
		}
		line("Time", elapsed)
		if res.RunKind != "destroy" {
			line("Resume", cmd("deploy"))
		}
		if sp.InState > 0 {
			line("Remove", cmd("destroy"))
		}
		if o.Log != "" {
			line("Details", st.Dim(fileURL(o.Log)))
		}
	default:
		headline, next := failureText(res)
		mark := st.Red("✗")
		if strings.HasPrefix(res.Outcome, "not approved") {
			mark = st.Dim("–")
		}
		fmt.Fprintf(&b, "  %s %s\n%s\n", mark, st.Bold(res.App+": "+headline), rule)
		if what := failedText(res); what != "" {
			for i, l := range term.Wrap(what, cardWidth-11, 2) {
				label := ""
				if i == 0 {
					label = "Failed"
				}
				line(label, l)
			}
		}
		line("Checks", checks)
		line("Time", elapsed)
		if res.Diagnosis != "" {
			line("Diagnosis", fileURL(res.Diagnosis))
		}
		if o.Log != "" {
			line("Details", st.Dim(fileURL(o.Log)))
		}
		line("Next", cmd(next))
	}
	b.WriteString(rule + "\n")
	return b.String()
}

// failureText is the headline of an unsuccessful run and the command to run next.
func failureText(res *Result) (headline, next string) {
	headline = res.Outcome
	if stage, _, ok := strings.Cut(headline, " failed: "); ok {
		headline = stage + " failed"
	}
	if headline == "" || headline == "awaiting approval" {
		headline = "failed"
	}
	switch {
	case strings.HasPrefix(res.Outcome, "not approved"):
		return "not approved, nothing was changed", "apply"
	case res.Outcome == "blocked" || strings.Contains(res.Failed, "blocked"):
		return "blocked by the checks", "show"
	case res.Diagnosis != "" || res.Outcome == "deployed with unhealthy services":
		return headline, "diagnose"
	case res.RunKind == "destroy":
		return headline, "destroy"
	}
	return headline, "deploy"
}

// failedText is what failed: the failing stage and its first line, else the error.
func failedText(res *Result) string {
	if strings.HasPrefix(res.Outcome, "not approved") {
		return ""
	}
	if res.Failed != "" {
		return res.Failed
	}
	return firstLine(res.Err)
}
