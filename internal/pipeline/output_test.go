package pipeline

import (
	"bytes"
	"os"
	"strings"
	"sync"
	"testing"
	"time"

	"infra-pilot/internal/gates"
	"infra-pilot/internal/report"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/term"
	"infra-pilot/internal/tf"
)

func cardFixture() (*Run, *spec.Spec) {
	r := &Run{ID: "20260101T000000Z", Plan: &tf.Summary{Create: 71, Delete: 2, Replace: 1, Risky: []tf.Change{{Address: "module.db.aws_db_instance.this", Actions: []string{"delete", "create"}}}},
		Gates: &gates.Report{MonthlyCost: "12.30 USD/month", Findings: []gates.Finding{{ID: "X", Accepted: "dev"}}},
		Review: &report.Review{RiskLevel: "medium", Recommendation: "approve_with_caution", Concerns: []report.ReviewConcern{
			{Severity: "low", Area: "Logging", Issue: "Log retention is short."},
			{Severity: "medium", Area: "Deployment spec / scanner profile", Issue: "The scanner profile was empty. The service, the generated Dockerfile and the health path were inferred from the repository layout, so verify the port and the health endpoint before approving this plan for anything beyond dev."},
		}}}
	s := &spec.Spec{Environment: "dev", Target: spec.Target{Cloud: "aws", Runtime: "serverless-container"}}
	return r, s
}

func TestApprovalCardBuiltInCost(t *testing.T) {
	pj, err := os.ReadFile("../tf/testdata/cost-voting.json")
	if err != nil {
		t.Fatal(err)
	}
	p := newTestP(t)
	r, s := cardFixture()
	r.Gates.MonthlyCost = "" // no Infracost key
	r.Cost = p.estimateCost(pj, s)
	want := "Cost     ~$4.33/day · $131.67/month (built-in estimate) — top: ALB $1.46/day"
	if card := p.approvalSummary(r, s); !strings.Contains(card, want) {
		t.Errorf("card missing %q:\n%s", want, card)
	}
	if req := p.approvalRequest(r, s, "apply", ""); !strings.HasPrefix(req.Cost, "~$4.33/day") {
		t.Errorf("approval screen cost = %q", req.Cost)
	}
	if res := p.Result(r, nil); res.Cost != "~$4.33/day · $131.67/month (built-in estimate)" {
		t.Errorf("result cost = %q", res.Cost)
	}
	r.Cost.UseInfracost("60.00 USD/month")
	if got := CostText(r); !strings.HasPrefix(got, "~$1.97/day · $60.00/month (infracost estimate)") {
		t.Errorf("Infracost must be preferred: %q", got)
	}
}

func TestStageLinesPlainAndColoured(t *testing.T) {
	for _, colour := range []bool{false, true} {
		p := newTestP(t)
		var ui bytes.Buffer
		p.UI, p.Display = &ui, Display{Color: colour}
		p.stageLine(Stage{Name: "plan", Status: "ok", Detail: "+71 to create · 0 change · 2 delete", Duration: 3 * time.Second})
		p.stageLine(Stage{Name: "build", Status: "failed", Detail: "docker build failed\nlots of log lines", Duration: time.Second})
		p.stageLine(Stage{Name: "build", Status: "skipped", Detail: "images reused"})
		out := ui.String()
		if hasEsc := strings.Contains(out, "\x1b["); hasEsc != colour {
			t.Fatalf("colour=%v but escape codes present=%v:\n%q", colour, hasEsc, out)
		}
		plain := term.Strip(out)
		if !strings.Contains(plain, "✓ plan") || !strings.Contains(plain, "✗ build") || !strings.Contains(plain, "– build") || strings.Contains(plain, "lots of log lines") {
			t.Fatalf("stage lines must be one concise line each:\n%s", plain)
		}
		if colour && (!strings.Contains(out, "\x1b[31m2 delete") || !strings.Contains(out, "\x1b[32m✓") || !strings.Contains(out, "\x1b[2m     3s")) {
			t.Errorf("deletions red, ✓ green, duration dim and right-aligned:\n%q", out)
		}
		if !colour && out != plain {
			t.Error("plain output must not change when stripped")
		}
	}
}

func TestApprovalCard(t *testing.T) {
	p := newTestP(t)
	r, s := cardFixture()
	card := p.approvalSummary(r, s)
	for _, want := range []string{
		"shop · dev · aws / serverless-container (ECS Fargate)",
		"Plan     +71 to create · 0 change · 2 delete · 1 replace",
		"⚠ module.db.aws_db_instance.this",
		"Checks   0 blocking · 1 accepted (risk register) · 0 advisory",
		"AI       medium risk · approve with caution",
		"Cost     ~0.41 USD/day",
		"Review   infra-pilot show shop --open  (opens in your browser)",
		"file://", "──────",
	} {
		if !strings.Contains(card, want) {
			t.Errorf("card missing %q:\n%s", want, card)
		}
	}
	if strings.Contains(card, "\x1b[") {
		t.Error("no colour unless Display.Color")
	}
	if strings.Contains(card, "[medium]") || strings.Contains(card, "scanner profile:") {
		t.Errorf("concerns must not carry the [severity] Area: prefix:\n%s", card)
	}
	// The medium concern comes first and is wrapped at word boundaries, at most 3 lines.
	lines := strings.Split(card, "\n")
	var concern []string
	for i, l := range lines {
		if strings.Contains(l, "• The scanner profile") {
			concern = append(concern, l)
			for _, m := range lines[i+1:] {
				if !strings.HasPrefix(m, "             ") || strings.Contains(m, "•") {
					break
				}
				concern = append(concern, m)
			}
		}
	}
	if len(concern) < 2 || len(concern) > 3 {
		t.Fatalf("concern should wrap over 2-3 lines:\n%s", strings.Join(concern, "\n"))
	}
	for _, l := range concern {
		if term.Width(l) > 2+cardWidth {
			t.Errorf("line wider than the card: %q", l)
		}
		if strings.Contains(l, "...") {
			t.Errorf("no mid-word cut: %q", l)
		}
	}
	if n := strings.Count(card, "\n"); n > 20 {
		t.Errorf("approval card should stay short, got %d lines", n)
	}

	p.Display.Color = true
	coloured := p.approvalSummary(r, s)
	if term.Strip(coloured) != card {
		t.Errorf("colour must not change the content:\n%s\n---\n%s", term.Strip(coloured), card)
	}
	if !strings.Contains(coloured, "\x1b[33mmedium risk") || !strings.Contains(coloured, "\x1b[31m2 delete") || !strings.Contains(coloured, "\x1b[33m1 replace") {
		t.Errorf("risk yellow, deletions red, replacements yellow:\n%q", coloured)
	}
}

func TestApprovalPrompt(t *testing.T) {
	p := newTestP(t)
	_, s := cardFixture()
	if got := p.approvalPrompt(s, "apply"); got != "Approve and deploy to AWS? [yes / no] › " {
		t.Errorf("apply prompt %q", got)
	}
	p.Cfg.Targets.AWS.Emulator = true
	if got := p.approvalPrompt(s, "destroy"); got != "DESTROY shop on AWS (local emulator)? [yes / no] › " {
		t.Errorf("destroy prompt %q", got)
	}
}

// fakeClock advances only when told to.
type fakeClock struct {
	mu sync.Mutex
	t  time.Time
}

func (c *fakeClock) now() time.Time { c.mu.Lock(); defer c.mu.Unlock(); return c.t }
func (c *fakeClock) add(d time.Duration) {
	c.mu.Lock()
	c.t = c.t.Add(d)
	c.mu.Unlock()
}

// syncBuf is a goroutine-safe buffer (the spinner writes from its own goroutine).
type syncBuf struct {
	mu sync.Mutex
	b  bytes.Buffer
}

func (s *syncBuf) Write(p []byte) (int, error) { s.mu.Lock(); defer s.mu.Unlock(); return s.b.Write(p) }
func (s *syncBuf) String() string              { s.mu.Lock(); defer s.mu.Unlock(); return s.b.String() }

// simulate runs a deploy's stages through p (no Terraform, no AI).
func simulate(p *P, clk *fakeClock) {
	r := &Run{start: map[string]time.Time{}}
	p.hooks(r)
	step := func(name, status, detail string, d time.Duration) {
		r.begin(name)
		clk.add(d)
		r.end(name, status, detail)
	}
	p.StageDone(Stage{Name: "target", Status: "ok", Detail: "aws:serverless-container (from deploy.yaml; --target to change)"})
	p.StageDone(Stage{Name: "spec", Status: "ok", Detail: "deployments/shop/deploy.yaml (reused)"})
	step("build", "skipped", "repository unchanged; images reused from run 1", 0)
	step("generate", "ok", "", time.Second)
	p.say("  • first Kubernetes deploy: a note")
	step("init", "ok", "", 7*time.Second)
	step("static", "ok", "fmt + validate", time.Second)
	step("plan", "ok", PlanText(tf.Summary{Create: 40}), 7*time.Second)
	step("gates", "passed", GatesText(0, 17, 1), 4*time.Second)
	step("review", "ok", "low risk · approve with caution", 18*time.Second)
	p.FlushPhases()
	r.begin("apply")
	c := newApplyCounter(&tf.Summary{Create: 2}, func(t string) { p.progressNote("apply", t) })
	_, _ = c.Write([]byte("module.a.x: Creating...\nmodule.a.x: Creation complete after 1s\nmodule.b.y: Creation complete after 2s\n"))
	clk.add(30 * time.Second)
	r.end("apply", "ok", c.summary(false))
	step("verify", "failed", "1/2 healthy; unhealthy: api\nmore", 5*time.Second)
	p.say("  Diagnosis: file:///x/diagnosis.md")
	p.FlushPhases()
}

func phaseP(t *testing.T, d Display) (*P, *syncBuf, *fakeClock) {
	p := newTestP(t)
	buf := &syncBuf{}
	p.UI, p.Display = buf, d
	clk := &fakeClock{t: time.Date(2026, 12, 4, 10, 0, 0, 0, time.UTC)}
	g := p.prog()
	g.now, g.tick = clk.now, time.Millisecond
	return p, buf, clk
}

func TestPhasesNonTTY(t *testing.T) {
	p, buf, clk := phaseP(t, Display{Phases: true})
	simulate(p, clk)
	out := buf.String()
	if strings.ContainsAny(out, "\r\x1b") {
		t.Fatalf("non-TTY output must have no carriage returns or escape codes:\n%q", out)
	}
	want := []string{
		"  • first Kubernetes deploy: a note",
		"  ✓ Prepare   ECS Fargate · spec reused · images reused",
		"  ✓ Validate  plan +40 to create · 0 change · 0 delete",
		"  ✓ Safety    0 blocking · 17 accepted · 1 advisory · low risk",
		"  ✓ Deploy    2/2 resources changed",
		"  ✗ Verify    verify failed",
		"1/2 healthy; unhealthy: api",
		"  Diagnosis: file:///x/diagnosis.md",
	}
	last := -1
	for _, w := range want {
		i := strings.Index(out, w)
		if i < 0 {
			t.Fatalf("missing %q in:\n%s", w, out)
		}
		if i < last {
			t.Errorf("%q out of order in:\n%s", w, out)
		}
		last = i
	}
	if strings.Contains(out, "more") {
		t.Error("only the first line of a failure is shown")
	}
	if n := strings.Count(out, "\n"); n != 8 {
		t.Errorf("one line per phase (+ note, failure detail, diagnosis), got %d lines:\n%s", n, out)
	}
	if !strings.Contains(out, "15s\n") || !strings.Contains(out, "22s\n") {
		t.Errorf("phase totals (Validate 15s, Safety 22s) right-aligned at the end:\n%s", out)
	}
}

func TestPhasesLiveTTY(t *testing.T) {
	p, buf, clk := phaseP(t, Display{Phases: true, Live: true, Color: true, Width: 100})
	simulate(p, clk)
	out := buf.String()
	if !strings.Contains(out, "\r\x1b[K") {
		t.Fatalf("live output redraws the phase line in place:\n%q", out)
	}
	if !strings.Contains(out, "apply · 2/2 resources") && !strings.Contains(out, "apply · 1/2 resources") {
		t.Errorf("apply progress (resources done/planned) on the live line:\n%q", out)
	}
	// What stays on screen: drop every live line (from \r\x1b[K up to the next \r or newline).
	final := term.Strip(screen(out))
	for _, w := range []string{"✓ Prepare", "✓ Validate  plan +40 to create", "✓ Safety", "✓ Deploy", "✗ Verify    verify failed", "• first Kubernetes deploy"} {
		if !strings.Contains(final, w) {
			t.Errorf("final screen missing %q:\n%s", w, final)
		}
	}
	if strings.Contains(final, "⠋") || strings.Contains(final, "⠙") {
		t.Errorf("no spinner may remain on screen:\n%s", final)
	}
}

// screen simulates a terminal for \r and \x1b[K: what remains visible line by line.
func screen(s string) string {
	var lines []string
	cur := ""
	for i := 0; i < len(s); i++ {
		switch {
		case s[i] == '\n':
			lines, cur = append(lines, cur), ""
		case s[i] == '\r':
			cur = ""
		case strings.HasPrefix(s[i:], "\x1b[K"):
			i += 2
		default:
			cur += s[i : i+1]
		}
	}
	return strings.Join(append(lines, cur), "\n")
}

func TestPhaseOf(t *testing.T) {
	for stage, want := range map[string]string{"target": "Prepare", "build": "Prepare", "plan": "Validate", "remediate": "Safety", "apply": "Deploy", "verify": "Verify", "triage": "Triage"} {
		if got := PhaseOf(stage); got != want {
			t.Errorf("%s → %s, want %s", stage, got, want)
		}
	}
}

func TestPhaseBlockedAndInterrupted(t *testing.T) {
	p, buf, clk := phaseP(t, Display{Phases: true})
	r := &Run{start: map[string]time.Time{}}
	p.hooks(r)
	r.begin("gates")
	r.end("gates", "blocked", GatesText(2, 0, 0))
	r.begin("review")
	r.end("review", "ok", "high risk · reject")
	p.FlushPhases()
	r.begin("init")
	clk.add(3 * time.Second)
	p.FlushPhases() // Ctrl+C while init runs
	out := buf.String()
	if !strings.Contains(out, "✗ Safety    2 blocking") || !strings.Contains(out, "✗ Validate  init stopped") {
		t.Errorf("blocked and interrupted phases are ✗:\n%s", out)
	}
	_ = clk
}

func TestDailyCostAndPlanText(t *testing.T) {
	if got := DailyCost("12.30 USD/month"); got != "~0.41 USD/day" {
		t.Error(got)
	}
	if DailyCost("") != "" || DailyCost("n/a") != "" {
		t.Error("unknown cost must be empty")
	}
	if got := PlanText(tf.Summary{Create: 1, Update: 2, Delete: 3}); got != "+1 to create · 2 change · 3 delete" {
		t.Error(got)
	}
}

func TestApplyCounterCountsReplacementsTwice(t *testing.T) {
	var seen []string
	c := newApplyCounter(&tf.Summary{Replace: 1, Update: 1}, func(s string) { seen = append(seen, s) })
	_, _ = c.Write([]byte("a: Destruction complete after 1s\na: Creation comp"))
	_, _ = c.Write([]byte("lete after 2s\nb: Modifications complete after 1s\nnoise\n"))
	if got := c.summary(false); got != "3/3 resources changed" {
		t.Errorf("summary %q (seen %v)", got, seen)
	}
	if len(seen) != 2 || seen[1] != "3/3 resources" {
		t.Errorf("progress reports %v", seen)
	}
}
