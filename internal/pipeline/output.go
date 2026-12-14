package pipeline

import (
	"bytes"
	"context"
	"fmt"
	"io"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"time"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/report"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/term"
	"infra-pilot/internal/tf"
)

// Display says how the concise output is drawn. The command layer sets it from the terminal;
// the zero value (tests, logs) is plain text with one line per stage.
type Display struct {
	Color  bool // ANSI colour: a real terminal, NO_COLOR unset, TERM not dumb
	Live   bool // redraw the current phase line in place (spinner, step, elapsed): a real terminal
	Phases bool // group stages into phases, one line each (concise mode); false: one line per stage (--verbose)
	Width  int  // terminal width for live lines (0: 100)
}

// Stages are grouped into phases in the concise output.
const (
	PhasePrepare  = "Prepare"
	PhaseValidate = "Validate"
	PhaseSafety   = "Safety"
	PhaseDeploy   = "Deploy"
	PhaseVerify   = "Verify"
)

var stagePhase = map[string]string{
	"target": PhasePrepare, "spec": PhasePrepare, "build": PhasePrepare, "generate": PhasePrepare,
	"init": PhaseValidate, "static": PhaseValidate, "plan": PhaseValidate,
	"gates": PhaseSafety, "review": PhaseSafety, "remediate": PhaseSafety,
	"apply": PhaseDeploy, "verify": PhaseVerify,
}

// PhaseOf returns the phase of a stage (an unknown stage is its own phase).
func PhaseOf(stage string) string {
	if ph, ok := stagePhase[stage]; ok {
		return ph
	}
	if stage == "" {
		return ""
	}
	return strings.ToUpper(stage[:1]) + stage[1:]
}

// phaseState is the phase being drawn.
type phaseState struct {
	name    string
	start   time.Time
	stages  []Stage
	running []string // steps begun and not ended, in order
	extra   string   // progress of the current step (e.g. "12/40 resources")
}

// progress draws phases: on a live terminal one line that updates in place (spinner, current
// step, elapsed time) and is replaced by a final ✓/✗ line; otherwise only the final lines.
// It is safe for concurrent use (generate and build run in parallel).
type progress struct {
	mu     sync.Mutex
	w      io.Writer
	st     term.Style
	live   bool
	width  int
	labels map[string]string // phase display names (Deploy → Destroy for a destroy run)
	cur    *phaseState
	shown  bool // a live line is on screen
	frame  int
	stop   chan struct{}
	now    func() time.Time
	tick   time.Duration
}

var spinnerFrames = []string{"⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"}

func newProgress(w io.Writer, d Display) *progress {
	width := d.Width
	if width <= 0 {
		width = 100
	}
	return &progress{w: w, st: term.Style{On: d.Color}, live: d.Live, width: width, labels: map[string]string{},
		now: time.Now, tick: 120 * time.Millisecond}
}

// Write passes concise output through, keeping it above the live line.
func (g *progress) Write(b []byte) (int, error) {
	g.mu.Lock()
	defer g.mu.Unlock()
	g.clear()
	n, err := g.w.Write(b)
	if len(b) > 0 && b[len(b)-1] == '\n' {
		g.draw()
	}
	return n, err
}

// begin marks a step as started.
func (g *progress) begin(stage string) {
	g.mu.Lock()
	defer g.mu.Unlock()
	g.enter(PhaseOf(stage), g.now())
	g.cur.running = append(g.cur.running, stage)
	g.cur.extra = ""
	g.draw()
}

// end records a finished step; a failure finishes its phase at once.
func (g *progress) end(st Stage) {
	g.mu.Lock()
	defer g.mu.Unlock()
	g.enter(PhaseOf(st.Name), g.now().Add(-st.Duration))
	ph := g.cur
	for i, n := range ph.running {
		if n == st.Name {
			ph.running = append(ph.running[:i], ph.running[i+1:]...)
			break
		}
	}
	ph.extra = ""
	ph.stages = append(ph.stages, st)
	if st.Status == "failed" {
		g.finish()
		return
	}
	g.draw()
}

// setProgress shows how far the current step is (live line only; ignored without a phase).
func (g *progress) setProgress(text string) {
	g.mu.Lock()
	defer g.mu.Unlock()
	if g.cur != nil {
		g.cur.extra = text
		g.draw()
	}
}

// flush finishes the current phase (before approval, at the end of a command).
func (g *progress) flush() {
	g.mu.Lock()
	defer g.mu.Unlock()
	g.finish()
}

// enter makes name the current phase, finishing the previous one.
func (g *progress) enter(name string, start time.Time) {
	if g.cur != nil && g.cur.name == name {
		if start.Before(g.cur.start) {
			g.cur.start = start
		}
		return
	}
	g.finish()
	g.cur = &phaseState{name: name, start: start}
	if g.live && g.stop == nil {
		g.stop = make(chan struct{})
		go g.spin(g.stop, g.tick)
	}
}

func (g *progress) spin(stop chan struct{}, every time.Duration) {
	t := time.NewTicker(every)
	defer t.Stop()
	for {
		select {
		case <-stop:
			return
		case <-t.C:
			g.mu.Lock()
			g.frame++
			g.draw()
			g.mu.Unlock()
		}
	}
}

// finish prints the final line of the current phase.
func (g *progress) finish() {
	ph := g.cur
	if ph == nil {
		return
	}
	g.clear()
	g.cur = nil
	if g.stop != nil {
		close(g.stop)
		g.stop = nil
	}
	fmt.Fprint(g.w, g.finalLine(ph))
}

func (g *progress) label(name string) string {
	if l, ok := g.labels[name]; ok {
		return l
	}
	return name
}

// factWidth is the room for the key fact of a phase line.
const factWidth = 58

func (g *progress) finalLine(ph *phaseState) string {
	st := g.st
	status, failed := phaseStatus(ph)
	elapsed := st.Dim(term.PadLeft(fmtDur(g.now().Sub(ph.start)), 7))
	var fact, more string
	switch {
	case failed != nil:
		fact = failed.Name + " " + failed.Status
		if d := strings.TrimSpace(firstLine(failed.Detail)); d != "" {
			for _, l := range term.Wrap(d, 76, 2) {
				more += "              " + st.Dim(l) + "\n"
			}
		}
	case len(ph.running) > 0: // interrupted: the step never ended
		status, fact = "failed", ph.running[0]+" stopped"
	default:
		fact = phaseFact(ph.stages)
	}
	fact = highlight(st, term.Truncate(fact, factWidth))
	name := st.Bold(term.PadRight(g.label(ph.name), 9))
	return fmt.Sprintf("  %s %s %s%s\n%s", st.Mark(status), name, term.PadRight(fact, factWidth), elapsed, more)
}

// phaseStatus is failed when a step failed or the checks stayed blocked, skipped when every
// step was skipped, else ok. It returns the step that failed.
func phaseStatus(ph *phaseState) (string, *Stage) {
	blocked, skipped := false, len(ph.stages) > 0
	for i := range ph.stages {
		s := &ph.stages[i]
		switch s.Status {
		case "failed":
			return "failed", s
		case "stopped":
			return "stopped", s
		case "blocked", "still-blocked":
			blocked = true
		case "resolved":
			blocked = false
		}
		if s.Status != "skipped" {
			skipped = false
		}
	}
	switch {
	case blocked:
		return "blocked", nil
	case skipped:
		return "skipped", nil
	}
	return "ok", nil
}

// draw redraws the live line (caller holds the lock).
func (g *progress) draw() {
	if !g.live || g.cur == nil {
		return
	}
	ph := g.cur
	step := strings.Join(ph.running, " + ")
	if step == "" && len(ph.stages) > 0 {
		step = ph.stages[len(ph.stages)-1].Name + " done"
	}
	if ph.extra != "" {
		step += " · " + ph.extra
	}
	elapsed := fmtDur(g.now().Sub(ph.start))
	room := g.width - 2 - 2 - 10 - len(elapsed) - 3
	line := fmt.Sprintf("  %s %s %s  %s", g.st.Cyan(spinnerFrames[g.frame%len(spinnerFrames)]),
		g.st.Bold(term.PadRight(g.label(ph.name), 9)), term.Truncate(step, max(10, room)), g.st.Dim(elapsed))
	fmt.Fprint(g.w, "\r\x1b[K"+line)
	g.shown = true
}

// clear removes the live line (caller holds the lock).
func (g *progress) clear() {
	if g.shown {
		fmt.Fprint(g.w, "\r\x1b[K")
		g.shown = false
	}
}

// phaseFact is the key fact of a finished phase, e.g. "ECS Fargate · spec reused · images reused".
func phaseFact(stages []Stage) string {
	var facts []string
	for _, s := range stages {
		if f := stageFact(s); f != "" {
			facts = append(facts, f)
		}
	}
	return strings.Join(facts, " · ")
}

// stageFact is the short form of a stage's detail in a phase line.
func stageFact(s Stage) string {
	d := strings.TrimSpace(firstLine(s.Detail))
	switch s.Name {
	case "target":
		tok, _, _ := strings.Cut(d, " ")
		if cloud, runtime, ok := strings.Cut(tok, ":"); ok {
			if f := RuntimeName(cloud, runtime); f != "" {
				return f
			}
		}
		return tok
	case "spec":
		if i, j := strings.LastIndex(d, "("), strings.LastIndex(d, ")"); i >= 0 && j > i {
			return "spec " + d[i+1:j]
		}
		return ""
	case "build":
		if s.Status == "skipped" {
			return "images reused"
		}
		return d
	case "generate", "init", "static":
		return ""
	case "plan":
		return "plan " + d
	case "review":
		risk, _, _ := strings.Cut(d, " · ")
		return risk
	case "remediate":
		if s.Status == "resolved" {
			return "fixed by the agent (" + d + ")"
		}
		return "still blocked after " + d
	}
	return d
}

// fmtDur is "7s", "1m03s" or "1h02m".
func fmtDur(d time.Duration) string {
	d = d.Round(time.Second)
	switch {
	case d < time.Minute:
		return fmt.Sprintf("%ds", int(d.Seconds()))
	case d < time.Hour:
		return fmt.Sprintf("%dm%02ds", int(d.Minutes()), int(d.Seconds())%60)
	}
	return fmt.Sprintf("%dh%02dm", int(d.Hours()), int(d.Minutes())%60)
}

// The terminal shows only what the engineer needs: one line per phase (or per stage with
// --verbose), a short approval card with a link to the full review, and the outcome.
// Everything else goes to the run log (p.Out), or to the terminal too with --verbose.

// style is the colour style of the concise output.
func (p *P) style() term.Style { return term.Style{On: p.Display.Color} }

// prog returns the phase renderer (nil unless Display.Phases).
func (p *P) prog() *progress {
	if !p.Display.Phases || p.UI == nil {
		return nil
	}
	p.progMu.Lock()
	defer p.progMu.Unlock()
	if p.progr == nil || p.progr.w != p.UI {
		p.progr = newProgress(p.UI, p.Display)
	}
	return p.progr
}

// ui is where concise output goes: through the phase renderer when there is one, so that
// lines stay above the live phase line.
func (p *P) ui() io.Writer {
	if g := p.prog(); g != nil {
		return g
	}
	if p.UI == nil {
		return io.Discard
	}
	return p.UI
}

// UIWriter is the concise output for the command layer (keeps lines above the live phase line).
func (p *P) UIWriter() io.Writer { return p.ui() }

// Style is the colour style of the concise output, for the command layer.
func (p *P) Style() term.Style { return p.style() }

// say writes a concise line for the engineer.
func (p *P) say(f string, a ...any) {
	if p.UI != nil {
		fmt.Fprintf(p.ui(), f+"\n", a...)
	}
}

// FlushPhases finishes the phase line on screen (before a prompt, at the end of a command).
func (p *P) FlushPhases() {
	if g := p.prog(); g != nil {
		g.flush()
	}
}

// progressNote shows how far a long step is (apply: resources done / planned).
func (p *P) progressNote(stage, text string) {
	if g := p.prog(); g != nil {
		g.setProgress(text)
	}
	p.emit(Event{Kind: EventProgress, Stage: Stage{Name: stage}, Detail: text})
}

// StageDone reports a stage the command layer ran itself (target selection).
func (p *P) StageDone(st Stage) { p.stageLine(st) }

// stageLine is called when a stage ends.
func (p *P) stageLine(st Stage) {
	if g := p.prog(); g != nil {
		g.end(st)
	} else if p.UI != nil {
		s := p.style()
		detail := st.Detail
		if st.Status == "failed" {
			detail = firstLine(detail)
		}
		detail = highlight(s, term.Truncate(strings.TrimSpace(detail), 62))
		fmt.Fprintf(p.UI, "  %s %-9s %s%s\n", s.Mark(st.Status), st.Name, term.PadRight(detail, 62), s.Dim(term.PadLeft(fmtDur(st.Duration), 7)))
	}
	p.emit(Event{Kind: EventStageEnd, Stage: st})
}

// fileURL turns a path into a clickable file:// link.
func fileURL(path string) string {
	return (&url.URL{Scheme: "file", Path: path}).String()
}

// PlanText is the human form of plan counts: "+40 to create · 0 change · 0 delete" (replacements
// only when there are some).
func PlanText(sum tf.Summary) string {
	t := fmt.Sprintf("+%d to create · %d change · %d delete", sum.Create, sum.Update, sum.Delete)
	if sum.Replace > 0 {
		t += fmt.Sprintf(" · %d replace", sum.Replace)
	}
	return t
}

// GatesText is the human form of the check counts.
func GatesText(blocking, accepted, advisory int) string {
	return fmt.Sprintf("%d blocking · %d accepted · %d advisory", blocking, accepted, advisory)
}

// Recommendation turns "approve_with_caution" into "approve with caution".
func Recommendation(r string) string { return strings.ReplaceAll(r, "_", " ") }

var (
	countRE = regexp.MustCompile(`\b(\d+) (blocking|delete|replace|unhealthy)\b`)
	riskRE  = regexp.MustCompile(`\b(low|medium|high|critical) risk\b`)
)

// highlight colours the facts that matter in plain text: blocking checks and deletions red,
// replacements yellow (when non-zero), and the AI risk level.
func highlight(st term.Style, s string) string {
	if !st.On {
		return s
	}
	s = countRE.ReplaceAllStringFunc(s, func(m string) string {
		parts := countRE.FindStringSubmatch(m)
		if n, _ := strconv.Atoi(parts[1]); n == 0 {
			return m
		}
		if parts[2] == "replace" {
			return st.Yellow(m)
		}
		return st.Red(m)
	})
	return riskRE.ReplaceAllStringFunc(s, func(m string) string {
		level, _, _ := strings.Cut(m, " ")
		return st.Risk(level, m)
	})
}

// friendlyRuntime maps cloud:runtime to the cloud's own product name.
var friendlyRuntime = map[string]string{
	"aws:serverless-container": "ECS Fargate", "aws:vm": "EC2", "aws:kubernetes": "EKS", "aws:function": "Lambda",
	"aws:compose-host": "docker compose on EC2", "aws:static": "S3 + CloudFront",
	"gcp:serverless-container": "Cloud Run", "gcp:vm": "Compute Engine", "gcp:kubernetes": "GKE", "gcp:function": "Cloud Functions",
	"gcp:static": "Cloud Storage + Cloud CDN",
}

// RuntimeName returns the product behind a runtime, e.g. "ECS Fargate" for aws serverless-container
// ("" when unknown).
func RuntimeName(cloud, runtime string) string { return friendlyRuntime[cloud+":"+runtime] }

// DescribeTarget is "aws / serverless-container (ECS Fargate)" for headers.
func DescribeTarget(cloud, runtime string) string {
	s := cloud + " / " + runtime
	if f := RuntimeName(cloud, runtime); f != "" {
		s += " (" + f + ")"
	}
	return s
}

// cloudName is "AWS" or "GCP", with "(local emulator)" when the target is an emulator.
func (p *P) cloudName(s *spec.Spec) string {
	n := strings.ToUpper(s.Target.Cloud)
	if p.Emulator(s) {
		n += " (local emulator)"
	}
	return n
}

// DailyCost turns infracost's "12.3456 USD/month" into "~0.41 USD/day" ("" when unknown).
func DailyCost(monthly string) string {
	f := strings.Fields(monthly)
	if len(f) == 0 {
		return ""
	}
	v, err := strconv.ParseFloat(f[0], 64)
	if err != nil {
		return ""
	}
	cur := "USD"
	if len(f) > 1 {
		cur, _, _ = strings.Cut(f[1], "/")
	}
	return fmt.Sprintf("~%.2f %s/day", v/30, cur)
}

// estimateCost prices the plan with the built-in table (nil when the plan cannot be read).
func (p *P) estimateCost(planJSON []byte, s *spec.Spec) *tf.Cost {
	region := p.Cfg.Targets.AWS.Region
	if s.Target.Cloud == "gcp" {
		region = "gcp:" + p.Cfg.Targets.GCP.Region
	}
	c, err := tf.EstimateCost(planJSON, region)
	if err != nil {
		return nil
	}
	if p.Emulator(s) {
		c.Assumptions = append(c.Assumptions, "Deployed to the local emulator, which costs nothing: the estimate is what this plan would cost in the real cloud.")
	}
	return c
}

// CostText is the cost line of the approval card and screen: "~$3.85/day · $117.07/month
// (built-in estimate) — top: NAT gateway $1.08/day" ("stops ~…" for a destroy plan). Runs
// recorded before the built-in estimate fall back to the Infracost total ("" when unknown).
func CostText(r *Run) string {
	if r.Cost == nil {
		if r.Gates != nil {
			if c := DailyCost(r.Gates.MonthlyCost); c != "" {
				return c + " (infracost estimate)"
			}
		}
		return ""
	}
	s := r.Cost.Summary()
	if top := r.Cost.Top(1); top != "" {
		s += " — " + top
	}
	return s
}

// cardWidth is the width of the approval card rules.
const cardWidth = 74

// approvalSummary is the approval card shown before the yes/no prompt.
func (p *P) approvalSummary(r *Run, s *spec.Spec) string {
	st := p.style()
	var b strings.Builder
	w := func(f string, a ...any) { fmt.Fprintf(&b, f+"\n", a...) }
	rule := "  " + st.Dim(term.Rule(cardWidth))
	const pad = "           " // aligns with the values after the labels
	w("")
	w("%s", rule)
	w("  %s", st.Bold(fmt.Sprintf("%s · %s · %s", p.App, s.Environment, DescribeTarget(s.Target.Cloud, s.Target.Runtime))))
	w("%s", rule)
	if r.Plan != nil {
		w("  Plan     %s", highlight(st, PlanText(*r.Plan)))
		for i, c := range r.Plan.Risky {
			if i == 3 {
				w(pad+"%s", st.Dim(fmt.Sprintf("… %d more destructive change(s) in the review", len(r.Plan.Risky)-3)))
				break
			}
			w(pad+"%s", st.Red(fmt.Sprintf("⚠ %s %v", c.Address, c.Actions)))
		}
	}
	if r.Gates != nil {
		bl, ac, ad := r.Gates.Counts()
		verified := ""
		if n := r.Gates.VerifiedCount(); n > 0 {
			verified = fmt.Sprintf(" · %d verified false positive", n)
		}
		w("  Checks   %s", highlight(st, fmt.Sprintf("%d blocking · %d accepted (risk register)%s · %d advisory", bl, ac, verified, ad)))
	}
	if r.Review != nil {
		lvl := r.Review.RiskLevel
		w("  AI       %s · %s", st.Risk(lvl, lvl+" risk"), Recommendation(r.Review.Recommendation))
		for _, c := range report.Concerns(p.ReportInput(r, s), 2) {
			bullet := st.Risk(c.Severity, "•")
			if strings.EqualFold(c.Severity, "low") {
				bullet = st.Dim("•")
			}
			for i, l := range term.Wrap(c.Issue, cardWidth-13, 3) {
				if i == 0 {
					w(pad+"%s %s", bullet, l)
				} else {
					w(pad+"  %s", l)
				}
			}
		}
	}
	if c := CostText(r); c != "" {
		w("  Cost     %s", c)
	}
	w("  Review   %s  %s", st.Cyan("infra-pilot show "+p.App+" --open"), st.Dim("(opens in your browser)"))
	w(pad+"%s", st.Dim(fileURL(p.ReportPath(r.ID))))
	w("%s", rule)
	return b.String()
}

// approvalPrompt is the question under the card: "Approve and deploy to AWS? [yes / no] ›"
// or "DESTROY shop on AWS? [yes / no] ›".
func (p *P) approvalPrompt(s *spec.Spec, verb string) string {
	st := p.style()
	if verb == "destroy" {
		return st.Bold(st.Red(strings.TrimSpace(approval.Prompt(verb, p.App+" on "+p.cloudName(s))))) + " "
	}
	return st.Bold(strings.TrimSpace(approval.Prompt(verb, p.cloudName(s)))) + " "
}

// applyCounter follows `terraform apply` output and counts finished resource operations
// ("Creation complete", "Modifications complete", "Destruction complete") against the plan, so
// the live phase line can show "12/40 resources".
type applyCounter struct {
	mu     sync.Mutex
	buf    []byte
	done   int
	total  int
	report func(string)
}

func newApplyCounter(sum *tf.Summary, report func(string)) *applyCounter {
	c := &applyCounter{report: report}
	if sum != nil {
		c.total = sum.Create + sum.Update + sum.Delete + 2*sum.Replace // a replacement is a destroy and a create
	}
	return c
}

var applyDone = [][]byte{[]byte(": Creation complete"), []byte(": Modifications complete"), []byte(": Destruction complete")}

func (c *applyCounter) Write(b []byte) (int, error) {
	c.mu.Lock()
	c.buf = append(c.buf, b...)
	changed := false
	for {
		i := bytes.IndexByte(c.buf, '\n')
		if i < 0 {
			break
		}
		line := c.buf[:i]
		for _, m := range applyDone {
			if bytes.Contains(line, m) {
				c.done++
				changed = true
				break
			}
		}
		c.buf = c.buf[i+1:]
	}
	text := c.text()
	c.mu.Unlock()
	if changed && c.report != nil {
		c.report(text)
	}
	return len(b), nil
}

func (c *applyCounter) text() string {
	if c.total > 0 {
		return fmt.Sprintf("%d/%d resources", min(c.done, c.total), c.total)
	}
	return fmt.Sprintf("%d resources", c.done)
}

// summary is the detail of the finished apply stage.
func (c *applyCounter) summary(destroy bool) string {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.done == 0 && c.total == 0 {
		return ""
	}
	verb := "changed"
	if destroy {
		verb = "destroyed"
	}
	return strings.TrimSpace(fmt.Sprintf("%s %s", c.text(), verb))
}

// reviewContext gives the review the dev profile and the environment's profile from the
// configuration (custom profiles in infra-pilot.yaml replace the built-in ones).
func (p *P) reviewContext(env string) report.ReviewContext {
	var rc report.ReviewContext
	if p.Cfg == nil {
		return rc
	}
	if d, ok := p.Cfg.Profile(config.DefaultEnvironment); ok {
		rc.Dev = &d
	}
	if e, ok := p.Cfg.Profile(env); ok {
		rc.Env = &e
	}
	return rc
}

// ReportPath is the HTML review of a run.
func (p *P) ReportPath(id string) string { return filepath.Join(p.RunDir(id), "review.html") }

// ReportInput assembles everything the review report shows for a run.
func (p *P) ReportInput(r *Run, s *spec.Spec) report.Input {
	dir := p.RunDir(r.ID)
	planJSON, _ := os.ReadFile(filepath.Join(dir, "plan.json")) // #nosec G304 -- plan of the run directory
	planText, _ := os.ReadFile(filepath.Join(dir, "plan.txt"))  // #nosec G304 -- plan of the run directory
	specYAML, _ := os.ReadFile(p.SpecPath())
	in := report.Input{
		App: p.App, Environment: r.Environment, RunID: r.ID, Kind: r.Kind, Outcome: r.Outcome,
		Started: r.Started, Fingerprint: r.Fingerprint, Spec: s, SpecYAML: string(specYAML),
		PlanJSON: planJSON, PlanText: string(planText), Summary: r.Plan, Gates: r.Gates, Cost: r.Cost, Review: r.Review,
		Remediations: r.Remediations, Approval: r.Approval, TerraformFiles: report.TerraformFiles(p.TFDir()),
	}
	rc := p.reviewContext(r.Environment)
	in.DevProfile, in.EnvProfile = rc.Dev, rc.Env
	if s != nil {
		in.Target = s.Target.Cloud + " / " + s.Target.Runtime
		in.TargetName = RuntimeName(s.Target.Cloud, s.Target.Runtime)
	}
	for _, u := range r.Live {
		in.Meta = append(in.Meta, [2]string{"Live endpoint", u})
	}
	for _, st := range r.Stages {
		in.Meta = append(in.Meta, [2]string{"Stage: " + st.Name, fmt.Sprintf("%s %s (%s)", st.Status, st.Detail, st.Duration.Round(time.Second))})
	}
	for _, c := range r.LLM {
		in.Meta = append(in.Meta, [2]string{"AI call", fmt.Sprintf("%s %s · %d in / %d out tokens · %s", c.Provider, c.Model, c.InputTokens, c.OutputTokens, c.Duration.Round(time.Second))})
	}
	for _, i := range r.Images {
		in.Meta = append(in.Meta, [2]string{"Image: " + i.Service, i.Ref})
	}
	return in
}

// WritePlanText saves the human-readable `terraform show` of the saved plan as plan.txt.
func (p *P) WritePlanText(ctx context.Context, r *Run) error {
	planBin := filepath.Join(p.RunDir(r.ID), "plan.bin")
	if !fileExists(planBin) {
		return fmt.Errorf("no saved plan for run %s", r.ID)
	}
	res, err := execx.Run(ctx, execx.Cmd{Name: p.Cfg.IaC.Binary, Args: []string{"show", "-no-color", planBin},
		Dir: p.TFDir(), Env: p.ExecEnv(), Timeout: 3 * time.Minute})
	if err != nil {
		return err
	}
	return os.WriteFile(filepath.Join(p.RunDir(r.ID), "plan.txt"), []byte(res.Stdout), 0o600)
}

// WriteReport writes plan.txt and review.html for a run and returns the report path.
func (p *P) WriteReport(ctx context.Context, r *Run, s *spec.Spec) (string, error) {
	if err := p.WritePlanText(ctx, r); err != nil {
		fmt.Fprintf(p.Out, "    note: plan.txt not written: %v\n", firstLine(err.Error()))
	}
	return report.Write(p.RunDir(r.ID), p.ReportInput(r, s))
}
