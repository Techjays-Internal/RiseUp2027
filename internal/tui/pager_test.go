package tui

import (
	"fmt"
	"path/filepath"
	"strings"
	"testing"

	tea "github.com/charmbracelet/bubbletea"
)

func wheel(m Model, b tea.MouseButton) Model {
	tm, _ := m.Update(tea.MouseMsg{Button: b, Action: tea.MouseActionPress})
	return tm.(Model)
}

func pressKey(m Model, t tea.KeyType) Model {
	tm, _ := m.Update(tea.KeyMsg{Type: t})
	return tm.(Model)
}

// TestRunLogScrollsAndFollows: the log pane follows the tail, pauses when scrolled up (keys or
// mouse wheel) with a "new lines" hint, and End resumes following.
func TestRunLogScrollsAndFollows(t *testing.T) {
	m := newModel(t, &fakeRun{})
	m.running, m.screen = true, screenRun
	m.job = &job{req: Request{Action: ActionDeploy}}
	m.resize()
	for i := range 100 {
		m.appendLog(fmt.Sprintf("line %d", i))
	}
	if !m.log.follow || !strings.Contains(m.View(), "line 99") {
		t.Fatalf("the pane follows the tail:\n%s", m.View())
	}
	m = pressKey(m, tea.KeyPgUp)
	if m.log.follow || strings.Contains(m.View(), "line 99") {
		t.Fatal("PgUp scrolls up and pauses following")
	}
	m.appendLog("line 100")
	m.appendLog("line 101")
	if v := m.View(); !strings.Contains(v, "↓ 2 new line(s) · End to follow") || strings.Contains(v, "line 101") {
		t.Fatalf("paused pane keeps its place and shows the hint:\n%s", v)
	}
	m = pressKey(m, tea.KeyEnd)
	if v := m.View(); !m.log.follow || !strings.Contains(v, "line 101") || strings.Contains(v, "paused") {
		t.Fatalf("End resumes following:\n%s", v)
	}
	m = pressKey(m, tea.KeyHome)
	if m.log.vp.YOffset != 0 || !strings.Contains(m.View(), "line 0 ") {
		t.Fatalf("Home goes to the first line:\n%s", m.View())
	}
	m = pressKey(m, tea.KeyEnd)
	m = wheel(m, tea.MouseButtonWheelUp)
	if m.log.follow {
		t.Fatal("the mouse wheel scrolls up and pauses")
	}
	for range 50 {
		m = wheel(m, tea.MouseButtonWheelDown)
	}
	if !m.log.follow {
		t.Fatal("scrolling back to the bottom resumes following")
	}
}

func TestRunLogIsBounded(t *testing.T) {
	m := newModel(t, &fakeRun{})
	for i := range maxLogLines + 10 {
		m.appendLog(fmt.Sprintf("line %d", i))
	}
	if len(m.logs) != maxLogLines || m.logs[0] != "line 10" {
		t.Fatalf("kept %d lines, first %q", len(m.logs), m.logs[0])
	}
}

// fixtureRun writes the files of a run under a root with a space in its path (as the real repo).
func fixtureRun(t *testing.T) (root, runDir string) {
	root = filepath.Join(t.TempDir(), "AI Bootcamp", "DevOps")
	tf := filepath.Join(root, "deployments", "shop", "terraform")
	write(t, filepath.Join(tf, "providers.tf"), "provider \"aws\" {}\n")
	write(t, filepath.Join(tf, "main.tf"), "module \"web\" {\n\tsource = \"x\"\n}\n")
	write(t, filepath.Join(tf, "custom.tf"), "# custom\n")
	write(t, filepath.Join(tf, "outputs.tf"), "output \"url\" {}\n")
	runDir = filepath.Join(root, ".infra-pilot", "runs", "shop", "20261203T100000Z")
	write(t, filepath.Join(runDir, "review.html"), "<html>")
	write(t, filepath.Join(root, ".infra-pilot", "runs", "shop", "last.log"), "detail one\ndetail two\n")
	return root, runDir
}

func modelAt(t *testing.T, root string, f *fakeRun, planText func(string, string, string) (string, error), opened *[]string) Model {
	t.Helper()
	m := New(Options{Root: root, ConfigPath: "/p/infra-pilot.yaml", Runner: f.run, PlanText: planText,
		Open: func(p string) error { *opened = append(*opened, p); return nil }})
	tm, _ := m.Update(tea.WindowSizeMsg{Width: 200, Height: 50})
	m = tm.(Model)
	m, _ = m.startRun(ActionDeploy, "shop")
	return m
}

// runCmd runs a command returned by the model (the plan is read off the UI loop) and feeds the
// message back.
func runCmd(t *testing.T, m Model, cmd tea.Cmd) Model {
	t.Helper()
	if cmd == nil {
		t.Fatal("expected a command")
	}
	tm, _ := m.Update(cmd())
	return tm.(Model)
}

// TestApprovalShowsFilesAndViewers: the approval screen names the Terraform code, plan.txt,
// review.html and last.log with file:// links; p, c, l open the viewers and o the browser, and
// none of them (nor typing yes inside a viewer) approves.
func TestApprovalShowsFilesAndViewers(t *testing.T) {
	root, runDir := fixtureRun(t)
	write(t, filepath.Join(runDir, "plan.txt"), "Terraform will perform the following actions:\n  # module.web.aws_s3_bucket.this will be created\n")
	f := &fakeRun{review: filepath.Join(runDir, "review.html"), logLines: 30}
	var opened []string
	m := modelAt(t, root, f, nil, &opened)
	m = pump(t, m, atApproval)
	v := m.View()
	for _, want := range []string{
		"[c] Terraform", "AI%20Bootcamp/DevOps/deployments/shop/terraform/main.tf", "+ custom.tf, providers.tf, outputs.tf",
		"[p] Plan", "20261203T100000Z/plan.txt", "[o] Review", "review.html", "[l] Log", "last.log",
		"l log · p plan · c code · o review in browser",
	} {
		if !strings.Contains(v, want) {
			t.Errorf("approval screen missing %q:\n%s", want, v)
		}
	}

	// p: plan.txt in the pager; typing yes + enter there leaves the viewer, never approves.
	m, cmd := press(m, "p")
	m = runCmd(t, m, cmd)
	if m.screen != screenPager || !strings.Contains(m.View(), "will be created") || !strings.Contains(m.View(), "plan.txt") {
		t.Fatalf("plan viewer expected:\n%s", m.View())
	}
	m = typeText(m, "yes")
	m, _ = press(m, "enter")
	if got, _ := f.decision(); got != nil || m.screen != screenApproval || m.confirming {
		t.Fatalf("a viewer must never approve; screen=%d confirming=%v", m.screen, m.confirming)
	}

	// c: main.tf first, then custom.tf, providers.tf, the rest.
	m, _ = press(m, "c")
	v = m.View()
	if m.screen != screenPager {
		t.Fatalf("code viewer expected:\n%s", v)
	}
	text := strings.Join(m.pg.lines, "\n")
	iMain, iCustom, iProv, iOut := strings.Index(text, "main.tf"), strings.Index(text, "custom.tf"), strings.Index(text, "providers.tf"), strings.Index(text, "outputs.tf")
	if iMain < 0 || iMain > iCustom || iCustom > iProv || iProv > iOut || !strings.Contains(text, "    source = \"x\"") {
		t.Fatalf("code order main, custom, providers, rest (tabs expanded):\n%s", text)
	}
	m, _ = press(m, "esc")

	// l: the run's output, with the path of last.log; tab shows last.log itself.
	m, _ = press(m, "l")
	v = m.View()
	if m.screen != screenPager || !strings.Contains(v, "output line 30") || !strings.Contains(v, "last.log") || !strings.Contains(v, "AI%20Bootcamp") {
		t.Fatalf("log viewer with the last.log path expected:\n%s", v)
	}
	m = pressKey(m, tea.KeyTab)
	if !strings.Contains(m.View(), "detail two") {
		t.Fatalf("tab shows last.log:\n%s", m.View())
	}
	m = pressKey(m, tea.KeyTab)
	if !strings.Contains(m.View(), "output line 30") {
		t.Fatalf("tab returns to the run output:\n%s", m.View())
	}
	m, _ = press(m, "q")
	if m.screen != screenApproval || m.running == false {
		t.Fatal("q leaves the viewer, not the program")
	}

	// o: the review in the browser.
	m, _ = press(m, "o")
	if len(opened) != 1 || opened[0] != filepath.Join(runDir, "review.html") {
		t.Fatalf("opened = %v", opened)
	}
	if got, _ := f.decision(); got != nil {
		t.Fatal("no viewer approves")
	}

	// Approve properly, then the result screen has the same files and viewers.
	m, _ = press(m, "a")
	m = typeText(m, "yes")
	m, _ = press(m, "enter")
	m = pump(t, m, finished)
	if got, _ := f.decision(); got == nil || !*got {
		t.Fatal("typed yes approves")
	}
	v = m.View()
	for _, want := range []string{"[c] Terraform", "[p] Plan", "[o] Review", "[l] Log", "l log · p plan · c code · o review"} {
		if !strings.Contains(v, want) {
			t.Errorf("result screen missing %q:\n%s", want, v)
		}
	}
	m, _ = press(m, "l")
	if m.screen != screenPager || !strings.Contains(m.View(), "output line 1") {
		t.Fatalf("the run history is visible from the result:\n%s", m.View())
	}
	m, _ = press(m, "l")
	if m.screen != screenResult {
		t.Fatal("l toggles back to the result")
	}
}

// TestPlanRenderedWhenPlanTxtMissing: without plan.txt the plan is rendered as
// `infra-pilot show --section plan` does (Options.PlanText).
func TestPlanRenderedWhenPlanTxtMissing(t *testing.T) {
	root, runDir := fixtureRun(t)
	write(t, filepath.Join(runDir, "plan.json"), "{}")
	var gotApp, gotRun, gotCfg string
	render := func(cfg, app, run string) (string, error) {
		gotCfg, gotApp, gotRun = cfg, app, run
		return "PLAN\n====\n[create] web (1)\n", nil
	}
	f := &fakeRun{review: filepath.Join(runDir, "review.html")}
	var opened []string
	m := modelAt(t, root, f, render, &opened)
	m = pump(t, m, atApproval)
	if !strings.Contains(m.View(), "not written: p renders it from plan.json") {
		t.Fatalf("missing plan.txt is explained:\n%s", m.View())
	}
	m, cmd := press(m, "p")
	m = runCmd(t, m, cmd)
	if m.screen != screenPager || !strings.Contains(m.View(), "[create] web (1)") || !strings.Contains(m.View(), "show --section plan") {
		t.Fatalf("rendered plan expected:\n%s", m.View())
	}
	if gotApp != "shop" || gotRun != "20261203T100000Z" || gotCfg != "/p/infra-pilot.yaml" {
		t.Fatalf("PlanText(%q, %q, %q)", gotCfg, gotApp, gotRun)
	}
	m, _ = press(m, "q", "r")
	pump(t, m, finished)
}

// TestBlockedPlanViewersStillRefuse: the viewers work on a blocked plan; it still cannot be
// approved.
func TestBlockedPlanViewersStillRefuse(t *testing.T) {
	root, runDir := fixtureRun(t)
	write(t, filepath.Join(runDir, "plan.txt"), "plan\n")
	f := &fakeRun{blocked: true, review: filepath.Join(runDir, "review.html")}
	var opened []string
	m := modelAt(t, root, f, nil, &opened)
	m = pump(t, m, atApproval)
	if v := m.View(); !strings.Contains(v, "BLOCKED") || !strings.Contains(v, "p plan · c code") {
		t.Fatalf("blocked screen lists the viewers:\n%s", v)
	}
	m, _ = press(m, "c", "q", "l", "q", "a")
	if m.confirming || m.screen != screenApproval {
		t.Fatal("a blocked plan never opens the prompt")
	}
	m, _ = press(m, "r")
	m = pump(t, m, finished)
	if got, _ := f.decision(); got == nil || *got {
		t.Fatal("blocked plan approved")
	}
}

func TestPagerSearch(t *testing.T) {
	m := newModel(t, &fakeRun{})
	var lines []string
	for i := range 200 {
		lines = append(lines, fmt.Sprintf("row %d", i))
	}
	lines[150] = "resource aws_s3_bucket"
	lines[180] = "another AWS_S3_BUCKET"
	m.openPager(pagerPlan, "Plan", "", "", strings.Join(lines, "\n"))
	m, _ = press(m, "/")
	m = typeText(m, "s3_bucket")
	m, _ = press(m, "enter")
	if v := m.View(); !strings.Contains(v, "resource aws_s3_bucket") || !strings.Contains(v, "1/2") {
		t.Fatalf("search jumps to the first match:\n%s", v)
	}
	m, _ = press(m, "n")
	if m.pg.cur != 1 || !strings.Contains(m.View(), "2/2") {
		t.Fatal("n moves to the next match")
	}
	m, _ = press(m, "N")
	if m.pg.cur != 0 {
		t.Fatal("N moves back")
	}
	if m.screen != screenPager {
		t.Fatal("typing q in the search must not leave")
	}
}

// TestLiveLogInViewer: the full-screen log keeps receiving the run's output, and the approval
// screen takes over when the approval arrives.
func TestLiveLogInViewer(t *testing.T) {
	m := newModel(t, &fakeRun{})
	m.running, m.screen = true, screenRun
	m.job = &job{req: Request{Action: ActionDeploy}}
	m.appendLog("first")
	m, _ = press(m, "l")
	if m.screen != screenPager {
		t.Fatal("l opens the log from the run view")
	}
	m.appendLog("second")
	if !strings.Contains(m.View(), "second") {
		t.Fatalf("live log:\n%s", m.View())
	}
	m, _ = press(m, "esc")
	if m.screen != screenRun {
		t.Fatal("esc returns to the run")
	}
}
