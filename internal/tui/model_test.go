package tui

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"

	tea "github.com/charmbracelet/bubbletea"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/health"
	"infra-pilot/internal/pipeline"
	"infra-pilot/internal/tf"
)

func write(t *testing.T, path, content string) {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, []byte(content), 0o644); err != nil {
		t.Fatal(err)
	}
}

func writeRun(t *testing.T, root, app string, r *pipeline.Run) {
	t.Helper()
	b, _ := json.Marshal(r)
	write(t, filepath.Join(root, ".infra-pilot", "runs", app, r.ID, "run.json"), string(b))
}

const specYAML = "apiVersion: infra-pilot/v1\napp: shop\nenvironment: dev\ntarget: {cloud: aws, runtime: serverless-container, region: us-east-1}\nservices:\n  - {name: web, image: nginx:1.29, port: 80, public: true, health_path: /, cpu: 256, memory: 512, replicas: 1}\n"

func TestLoadApps(t *testing.T) {
	root := t.TempDir()
	write(t, filepath.Join(root, "deployments", "shop", "deploy.yaml"), specYAML)
	writeRun(t, root, "shop", &pipeline.Run{ID: "20261201T000000Z", Kind: "deploy", Outcome: "apply failed"})
	writeRun(t, root, "shop", &pipeline.Run{ID: "20261202T000000Z", Kind: "deploy", Outcome: "deployed and healthy",
		Health: []health.Check{{Service: "web", OK: true, URL: "http://127.0.0.1:8080/"}}})
	write(t, filepath.Join(root, ".infra-pilot", "runs", "shop", "latest"), "20261202T000000Z\n")
	write(t, filepath.Join(root, ".infra-pilot", "runs", "shop", "20261202T000000Z", "review.html"), "<html>")
	write(t, filepath.Join(root, ".infra-pilot", "runs", "shop", "last.log"), "log\n")
	// No "latest" file: the newest run.json is used.
	write(t, filepath.Join(root, "deployments", "blog", "deploy.yaml"), "not: [valid")
	writeRun(t, root, "blog", &pipeline.Run{ID: "20261101T000000Z", Kind: "deploy", Outcome: "plan failed: x"})
	writeRun(t, root, "blog", &pipeline.Run{ID: "20261102T000000Z", Kind: "destroy", Outcome: "destroyed",
		Health: []health.Check{{Service: "web", OK: true, URL: "http://old/"}}})
	write(t, filepath.Join(root, "deployments", "fresh", ".source"), "/tmp/fresh\n")

	apps, err := LoadApps(root)
	if err != nil {
		t.Fatal(err)
	}
	if len(apps) != 3 || apps[0].Name != "blog" || apps[1].Name != "fresh" || apps[2].Name != "shop" {
		t.Fatalf("apps = %+v", apps)
	}
	shop := apps[2]
	if shop.Target != "aws/serverless-container" || shop.Outcome != "deployed and healthy" || shop.Endpoint != "http://127.0.0.1:8080/" ||
		shop.Review == "" || shop.LastLog == "" || shop.RunID != "20261202T000000Z" {
		t.Fatalf("shop = %+v", shop)
	}
	if blog := apps[0]; blog.Outcome != "destroyed" || blog.Endpoint != "" || blog.Target != "" {
		t.Fatalf("blog (newest run, destroyed, invalid spec) = %+v", blog)
	}
	if fresh := apps[1]; fresh.Outcome != "" || fresh.RunID != "" {
		t.Fatalf("fresh = %+v", fresh)
	}
	if apps, err := LoadApps(t.TempDir()); err != nil || apps != nil {
		t.Fatalf("no deployments dir: %v %v", apps, err)
	}
}

func TestLineWriter(t *testing.T) {
	var got []string
	w := &lineWriter{send: func(s string) { got = append(got, s) }}
	fmt.Fprint(w, "  ✓ plan ok\n  partial")
	fmt.Fprint(w, " line\r\nlast")
	w.flush()
	if strings.Join(got, "|") != "  ✓ plan ok|  partial line|last" {
		t.Fatalf("lines = %q", got)
	}
}

// --- model tests with a fake runner -------------------------------------------------------

func key(s string) tea.KeyMsg {
	switch s {
	case "enter":
		return tea.KeyMsg{Type: tea.KeyEnter}
	case "esc":
		return tea.KeyMsg{Type: tea.KeyEsc}
	case "ctrl+c":
		return tea.KeyMsg{Type: tea.KeyCtrlC}
	}
	return tea.KeyMsg{Type: tea.KeyRunes, Runes: []rune(s)}
}

func press(m Model, keys ...string) (Model, tea.Cmd) {
	var cmd tea.Cmd
	for _, k := range keys {
		var tm tea.Model
		tm, cmd = m.Update(key(k))
		m = tm.(Model)
	}
	return m, cmd
}

func typeText(m Model, s string) Model {
	for _, r := range s {
		m, _ = press(m, string(r))
	}
	return m
}

// pump feeds pipeline messages to the model until stop returns true.
func pump(t *testing.T, m Model, stop func(Model) bool) Model {
	t.Helper()
	deadline := time.After(5 * time.Second)
	for !stop(m) {
		select {
		case msg := <-m.job.ch:
			tm, _ := m.Update(msg)
			m = tm.(Model)
		case <-deadline:
			t.Fatalf("timed out; screen=%d view:\n%s", m.screen, m.View())
		}
	}
	return m
}

// fakeRun is a pipeline stand-in: it emits progress, asks for approval and reports the result.
type fakeRun struct {
	mu        sync.Mutex
	req       Request
	approved  *bool
	approvErr error
	blocked   bool
	verb      string
	ctxErr    error
	question  string // ApprovalRequest.Question
	concern   string // replaces the default concern
	review    string // ApprovalRequest.ReviewPath (default /runs/shop/<run>/review.html)
	logLines  int    // extra output lines before the approval
}

func (f *fakeRun) run(ctx context.Context, req Request, h Hooks) (string, error) {
	f.mu.Lock()
	f.req = req
	f.mu.Unlock()
	fmt.Fprintln(h.Log, "  ✓ spec      deployments/shop/deploy.yaml (reused)")
	h.Event(pipeline.Event{Kind: pipeline.EventRunStarted, RunID: "20261203T100000Z", RunKind: "deploy"})
	h.Event(pipeline.Event{Kind: pipeline.EventStageBegin, Stage: pipeline.Stage{Name: "plan"}})
	h.Event(pipeline.Event{Kind: pipeline.EventStageEnd, Stage: pipeline.Stage{Name: "plan", Status: "ok", Detail: "+3 ~0 -/+0 -1", Duration: 2 * time.Second}})
	h.Event(pipeline.Event{Kind: pipeline.EventStageBegin, Stage: pipeline.Stage{Name: "gates"}})
	h.Event(pipeline.Event{Kind: pipeline.EventStageEnd, Stage: pipeline.Stage{Name: "gates", Status: "passed", Detail: "blocking=0"}})
	for i := range f.logLines {
		fmt.Fprintf(h.Log, "  output line %d\n", i+1)
	}
	review := f.review
	if review == "" {
		review = "/runs/shop/20261203T100000Z/review.html"
	}
	concern := f.concern
	if concern == "" {
		concern = "database is replaced"
	}
	verb := f.verb
	if verb == "" {
		verb = "apply"
	}
	ok, err := h.Approve(ctx, pipeline.ApprovalRequest{App: "shop", RunID: "20261203T100000Z", Environment: "dev", Target: "aws/serverless-container",
		Verb: verb, ReviewPath: review, HasPlan: true, Blocked: f.blocked,
		Plan:     tf.Summary{Create: 3, Delete: 1, Risky: []tf.Change{{Address: "module.db.aws_db_instance.this", Actions: []string{"delete"}}}},
		Blocking: 0, Accepted: 1, Advisory: 2, Risk: "medium", Recommend: "approve with caution", Concerns: []string{concern}, ConcernSeverity: []string{"medium"},
		Question: f.question})
	f.mu.Lock()
	f.approved, f.approvErr, f.ctxErr = &ok, err, ctx.Err()
	f.mu.Unlock()
	if err != nil || !ok {
		return "/runs/shop/last.log", errors.New("not approved: approval declined")
	}
	h.Event(pipeline.Event{Kind: pipeline.EventFixRound, Round: 1, Max: 2, Detail: "route /api returned 502\nmore"})
	h.Event(pipeline.Event{Kind: pipeline.EventResult, RunID: "20261203T100000Z", Result: &pipeline.Result{RunID: "20261203T100000Z", Outcome: "deployed and healthy",
		Review: "/runs/shop/20261203T100000Z/review.html",
		Health: []health.Check{{Service: "web", Running: "1/1", OK: true, URL: "http://127.0.0.1:8080/"}, {Service: "web /api", OK: false, Detail: "502"}}}})
	return "/runs/shop/last.log", nil
}

func (f *fakeRun) decision() (*bool, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	return f.approved, f.approvErr
}

func newModel(t *testing.T, f *fakeRun) Model {
	t.Helper()
	m := New(Options{Root: t.TempDir(), ConfigPath: "/p/infra-pilot.yaml", AWSConfigPath: "/p/infra-pilot.aws.yaml", Runner: f.run,
		Open: func(string) error { return nil }})
	tm, _ := m.Update(appsMsg{apps: []App{{Name: "blog"}, {Name: "shop", Target: "aws/serverless-container", Outcome: "deployed and healthy", Endpoint: "http://127.0.0.1:8080/"}}})
	tm, _ = tm.Update(tea.WindowSizeMsg{Width: 120, Height: 40})
	return tm.(Model)
}

func atApproval(m Model) bool { return m.screen == screenApproval }
func finished(m Model) bool   { return !m.running && m.screen == screenResult }

func TestHomeShowsDeploymentsAndMode(t *testing.T) {
	m := newModel(t, &fakeRun{})
	v := m.View()
	for _, want := range []string{"LOCAL EMULATORS · infra-pilot.yaml", "shop", "aws/serverless-container", "✓ deployed and healthy", "endpoint http://127.0.0.1:8080/", "never run"} {
		if !strings.Contains(v, want) {
			t.Errorf("home missing %q:\n%s", want, v)
		}
	}
	m, _ = press(m, "a")
	if v := m.View(); !strings.Contains(v, "REAL AWS · infra-pilot.aws.yaml") {
		t.Errorf("AWS mode must be shown clearly:\n%s", v)
	}
	m, _ = press(m, "a")
	if m.aws {
		t.Error("toggle back failed")
	}
	noAWS := New(Options{ConfigPath: "/p/infra-pilot.yaml"})
	noAWS, _ = press(noAWS, "a")
	if noAWS.aws || !strings.Contains(noAWS.View(), "not available") {
		t.Error("toggle without an AWS config must be refused")
	}
}

func TestDeployApproveAndResult(t *testing.T) {
	f := &fakeRun{}
	m := newModel(t, f)
	m, _ = press(m, "j", "a", "enter") // select shop, switch to real AWS, deploy
	if m.screen != screenRun || !m.running {
		t.Fatalf("expected the run view, screen=%d", m.screen)
	}
	m = pump(t, m, atApproval)
	if f.req.Target != "shop" || f.req.Action != ActionDeploy || f.req.ConfigPath != "/p/infra-pilot.aws.yaml" || !f.req.AWS {
		t.Fatalf("request = %+v", f.req)
	}
	v := m.View()
	for _, want := range []string{"Approval required: APPLY this plan", "REAL AWS", "3 to create", "1 to delete", "⚠ module.db.aws_db_instance.this",
		"0 blocking · 1 accepted (risk register) · 2 advisory", "medium", "approve with caution", "• database is replaced", "review.html", "a approve"} {
		if !strings.Contains(v, want) {
			t.Errorf("approval screen missing %q:\n%s", want, v)
		}
	}
	// Enter alone, or typing yes without opening the prompt, approves nothing.
	m, _ = press(m, "enter", "e", "s")
	if got, _ := f.decision(); got != nil || m.screen != screenApproval {
		t.Fatal("no explicit approval yet")
	}
	m, _ = press(m, "a")
	if !m.confirming || !strings.Contains(m.View(), "Type yes and press Enter to apply this plan") {
		t.Fatalf("confirm prompt expected:\n%s", m.View())
	}
	m = typeText(m, "y")
	m, _ = press(m, "enter")
	if got, _ := f.decision(); got != nil || !strings.Contains(m.View(), "type yes") {
		t.Fatal("\"y\" alone must not approve")
	}
	m, _ = press(m, "esc") // back out, then approve properly
	m, _ = press(m, "a")
	m = typeText(m, "yes")
	m, _ = press(m, "enter")
	m = pump(t, m, finished)
	if got, err := f.decision(); got == nil || !*got || err != nil {
		t.Fatalf("approval not delivered: %v %v", got, err)
	}
	v = m.View()
	for _, want := range []string{"✓ shop deployed and healthy", "OK", "FAIL", "Live      http://127.0.0.1:8080/", "502", "Checks    1/2 passed",
		"Remove    infra-pilot destroy shop --aws", "self-healing round 1/2 — route /api returned 502"} {
		if !strings.Contains(v+strings.Join(stageMarkers(m), "\n"), want) {
			t.Errorf("result missing %q:\n%s", want, v)
		}
	}
	if len(m.rows) < 2 || m.rows[0].name != "plan" || m.rows[0].status != "ok" || m.rows[1].status != "passed" {
		t.Errorf("stage rows = %+v", m.rows)
	}
	if !strings.Contains(strings.Join(m.logs, "\n"), "✓ spec") {
		t.Errorf("log pane missing the concise output: %q", m.logs)
	}
	m, _ = press(m, "enter")
	if m.screen != screenHome {
		t.Fatal("enter returns home")
	}
}

func stageMarkers(m Model) []string {
	var out []string
	for _, r := range m.rows {
		out = append(out, r.marker)
	}
	return out
}

func TestRejectDoesNotApprove(t *testing.T) {
	f := &fakeRun{verb: "destroy"}
	m := newModel(t, f)
	m, _ = press(m, "j", "x")
	m = pump(t, m, atApproval)
	if f.req.Action != ActionDestroy || !strings.Contains(m.View(), "DESTROY this deployment") {
		t.Fatalf("destroy approval expected: %+v\n%s", f.req, m.View())
	}
	m, _ = press(m, "r")
	m = pump(t, m, finished)
	if got, _ := f.decision(); got == nil || *got {
		t.Fatal("reject must deliver false")
	}
	if !strings.Contains(m.View(), "✗ not approved") {
		t.Errorf("result should show the error:\n%s", m.View())
	}
}

func TestBlockedPlanCannotBeApproved(t *testing.T) {
	f := &fakeRun{blocked: true}
	m := newModel(t, f)
	m, _ = press(m, "enter")
	m = pump(t, m, atApproval)
	m, _ = press(m, "a")
	if m.confirming || !strings.Contains(m.View(), "cannot be approved") {
		t.Fatalf("blocked plan must not open the confirm prompt:\n%s", m.View())
	}
	// Even a forced prompt refuses.
	m.confirming = true
	m.input.Focus()
	m = typeText(m, "yes")
	m, _ = press(m, "enter")
	m = pump(t, m, finished)
	if got, _ := f.decision(); got == nil || *got {
		t.Fatal("a blocked plan was approved")
	}
}

func TestQuitDuringApprovalRefusesAndCancels(t *testing.T) {
	f := &fakeRun{}
	m := newModel(t, f)
	m, _ = press(m, "enter")
	m = pump(t, m, atApproval)
	m, cmd := press(m, "q")
	if cmd != nil || !strings.Contains(m.View(), "press q again") {
		t.Fatal("first q during a run must ask for confirmation")
	}
	j := m.job
	m, cmd = press(m, "q")
	if cmd == nil {
		t.Fatal("second q must quit")
	}
	if !m.Wait(5 * time.Second) {
		t.Fatal("run did not stop")
	}
	if got, _ := f.decision(); got == nil || *got {
		t.Fatal("quitting must never approve")
	}
	if j.ctx.Err() == nil {
		t.Fatal("quitting must cancel the run")
	}
}

func TestNewRepoInput(t *testing.T) {
	f := &fakeRun{}
	m := newModel(t, f)
	m, _ = press(m, "n")
	if m.screen != screenInput {
		t.Fatal("n opens the repository prompt")
	}
	m = typeText(m, "../test-repos/Shop")
	m, _ = press(m, "enter")
	if m.screen != screenRun || m.runApp != "shop" {
		t.Fatalf("deploy should start: screen=%d app=%q", m.screen, m.runApp)
	}
	m = pump(t, m, atApproval)
	if f.req.Target != "../test-repos/Shop" || f.req.AWS || f.req.ConfigPath != "/p/infra-pilot.yaml" {
		t.Fatalf("request = %+v", f.req)
	}
	m, _ = press(m, "r")
	pump(t, m, finished)
}

func TestRunViewShowsStagesAndSpinner(t *testing.T) {
	m := newModel(t, &fakeRun{})
	m.running, m.screen = true, screenRun
	m.job = &job{req: Request{Action: ActionDeploy}}
	m.runApp = "shop"
	m.onEvent(pipeline.Event{Kind: pipeline.EventRunStarted, RunID: "r1", RunKind: "deploy"})
	m.onEvent(pipeline.Event{Kind: pipeline.EventStageBegin, Stage: pipeline.Stage{Name: "generate"}})
	m.onEvent(pipeline.Event{Kind: pipeline.EventStageBegin, Stage: pipeline.Stage{Name: "build"}})
	m.onEvent(pipeline.Event{Kind: pipeline.EventStageEnd, Stage: pipeline.Stage{Name: "build", Status: "failed", Detail: "docker build failed\nlog", Duration: 3 * time.Second}})
	m.onEvent(pipeline.Event{Kind: pipeline.EventRunStarted, RunID: "r2", RunKind: "deploy"})
	v := m.View()
	for _, want := range []string{"deploy shop", "run r2", "generate  running", "✗ build", "failed", "3s", "docker build failed", "deploy run r2"} {
		if !strings.Contains(v, want) {
			t.Errorf("run view missing %q:\n%s", want, v)
		}
	}
	if strings.Contains(v, "\nlog") {
		t.Error("stage details must stay on one line")
	}
}

func TestUIConfigLogViewer(t *testing.T) {
	root := t.TempDir()
	logf := filepath.Join(root, "last.log")
	write(t, logf, "line one\nline two\n")
	m := newModel(t, &fakeRun{})
	m.apps[1].LastLog = logf
	m, _ = press(m, "j", "l")
	if m.screen != screenPager || !strings.Contains(m.View(), "line two") {
		t.Fatalf("log viewer expected:\n%s", m.View())
	}
	m, _ = press(m, "esc")
	if m.screen != screenHome {
		t.Fatal("esc returns home")
	}
	m, _ = press(m, "k", "l")
	if m.screen != screenHome || !strings.Contains(m.View(), "no log") {
		t.Fatal("missing log must be reported")
	}
}

// TestStartRunsStraightIntoTheRunAndExits is the full-screen flow of `infra-pilot deploy` on a
// terminal: no home screen, the approval screen with the target's question, the result box,
// then Enter leaves the program with the run's result available to the command.
func TestStartRunsStraightIntoTheRunAndExits(t *testing.T) {
	f := &fakeRun{question: "Approve and deploy to AWS? [yes / no] › "}
	m := New(Options{Root: t.TempDir(), ConfigPath: "/p/infra-pilot.yaml", Runner: f.run, Open: func(string) error { return nil },
		Start: &Request{Action: ActionApply, Target: "shop"}, Single: true})
	cmd := m.Init()
	if cmd == nil {
		t.Fatal("Init must start the run")
	}
	tm, _ := m.Update(cmd())
	tm, _ = tm.Update(tea.WindowSizeMsg{Width: 120, Height: 40})
	m = tm.(Model)
	if m.screen != screenRun || !m.running {
		t.Fatalf("expected the run view at once, screen=%d", m.screen)
	}
	m = pump(t, m, atApproval)
	if f.req.Action != ActionApply || f.req.Target != "shop" {
		t.Fatalf("request = %+v", f.req)
	}
	m, _ = press(m, "a")
	if v := m.View(); !strings.Contains(v, "Approve and deploy to AWS? [yes / no] ›") || !strings.Contains(v, "anything else does not approve") {
		t.Fatalf("the approval question is shown:\n%s", v)
	}
	m = typeText(m, "yes")
	m, _ = press(m, "enter")
	m = pump(t, m, finished)
	if m.Result() == nil || m.RunErr() != nil || m.LogPath() != "/runs/shop/last.log" {
		t.Fatalf("result %+v err %v log %q", m.Result(), m.RunErr(), m.LogPath())
	}
	v := m.View()
	if !strings.Contains(v, "✓ shop deployed and healthy") || !strings.Contains(v, "enter exit") || strings.Contains(v, "\x1b[") {
		t.Errorf("result box without colour (Options.Color false):\n%s", v)
	}
	_, quit := press(m, "enter")
	if quit == nil || quit() != tea.Quit() {
		t.Error("enter on the result leaves the program in single-run mode")
	}
}

func TestApprovalConcernsWrapped(t *testing.T) {
	long := "The scanner profile was empty. The service, the generated Dockerfile and the health path were inferred from the repository layout, so verify the port and the health endpoint before approving this plan for anything beyond dev, and also the very long remainder that must be cut."
	f := &fakeRun{concern: long}
	m := newModel(t, f)
	tm, _ := m.Update(tea.WindowSizeMsg{Width: 80, Height: 40})
	m = tm.(Model)
	m, _ = press(m, "j", "enter")
	m = pump(t, m, atApproval)
	v := m.View()
	var lines []string
	for _, l := range strings.Split(v, "\n") {
		if strings.Contains(l, "The scanner") || (len(lines) > 0 && len(lines) < 4 && strings.HasPrefix(l, "             ") && !strings.Contains(l, "•")) {
			lines = append(lines, l)
		}
	}
	if len(lines) != 3 || !strings.HasSuffix(lines[2], "…") {
		t.Fatalf("a long concern wraps over at most 3 lines ending with …:\n%s", v)
	}
	for _, l := range lines {
		if len([]rune(l)) > 80 {
			t.Errorf("line wider than the screen: %q", l)
		}
	}
	m, _ = press(m, "r")
	pump(t, m, finished)
}

func TestNoChangeOutcomesInAppList(t *testing.T) {
	if g := glyph(pipeline.OutcomeUpToDate); g != "✓" {
		t.Errorf("up to date glyph %q", g)
	}
	if g := glyph(pipeline.OutcomeNothingToDestroy); g != "–" {
		t.Errorf("nothing to destroy glyph %q", g)
	}
	if s := outcomeText(App{Outcome: pipeline.OutcomeNothingToDestroy, RunKind: "destroy"}); strings.Contains(s, "(destroy)") {
		t.Errorf("outcome text %q", s)
	}
}

// applyRun is a pipeline stand-in that sits in terraform apply (a graceful section) until it is
// stopped, then asks keep or destroy like pipeline.afterStop.
type applyRun struct {
	mu       sync.Mutex
	graceful bool // the apply saw the graceful interrupt
	killed   bool // the run's context was cancelled (forced)
	decided  *pipeline.StopDecision
	decErr   error
}

func (f *applyRun) run(ctx context.Context, _ Request, h Hooks) (string, error) {
	h.Event(pipeline.Event{Kind: pipeline.EventRunStarted, RunID: "20261204T060630Z", RunKind: "deploy"})
	h.Event(pipeline.Event{Kind: pipeline.EventStageBegin, Stage: pipeline.Stage{Name: "apply"}})
	soft, leave := execx.StopperFrom(ctx).Graceful(nil)
	fmt.Fprintln(h.Log, "  applying")
	select {
	case <-soft:
		select { // Terraform finishes in-flight work; a forced stop may arrive meanwhile
		case <-ctx.Done():
		case <-time.After(150 * time.Millisecond):
		}
	case <-ctx.Done():
	}
	leave()
	f.mu.Lock()
	f.graceful, f.killed = true, ctx.Err() != nil
	f.mu.Unlock()
	if ctx.Err() != nil {
		return "", errors.New("terraform apply: command timed out and was killed")
	}
	h.Event(pipeline.Event{Kind: pipeline.EventStageEnd, Stage: pipeline.Stage{Name: "apply", Status: "stopped", Detail: "apply stopped by user: 2 of 5 resource(s) created"}})
	d, err := h.DecideStop(ctx, pipeline.StopInfo{App: "shop", RunID: "20261204T060630Z", RunKind: "deploy", Cloud: "AWS",
		Created: []string{"module.site.aws_s3_bucket.this", "module.site.aws_s3_bucket_policy.this"}, Planned: 5,
		InState: []string{"module.site.aws_s3_bucket.this", "module.site.aws_s3_bucket_policy.this"}})
	f.mu.Lock()
	f.decided, f.decErr = &d, err
	f.mu.Unlock()
	outcome := pipeline.OutcomeStoppedKept
	if d == pipeline.StopDestroy {
		outcome = "destroyed"
	}
	h.Event(pipeline.Event{Kind: pipeline.EventResult, RunID: "20261204T060630Z", Result: &pipeline.Result{App: "shop", RunID: "20261204T060630Z", RunKind: "deploy", Outcome: outcome,
		Stopped: &pipeline.StopRecord{Created: []string{"a", "b"}, Planned: 5, InState: 2, Decision: d}}})
	return "", nil
}

func (f *applyRun) state() (bool, bool, *pipeline.StopDecision) {
	f.mu.Lock()
	defer f.mu.Unlock()
	return f.graceful, f.killed, f.decided
}

func newApplyModel(t *testing.T, f *applyRun) Model {
	t.Helper()
	m := New(Options{Root: t.TempDir(), ConfigPath: "/p/infra-pilot.yaml", Runner: f.run, Open: func(string) error { return nil },
		Start: &Request{Action: ActionDeploy, Target: "shop"}, Single: true})
	tm, _ := m.Update(tea.WindowSizeMsg{Width: 140, Height: 40})
	tm, _ = tm.Update(startMsg{})
	m = tm.(Model)
	return pump(t, m, func(m Model) bool { return len(m.logs) > 0 }) // in terraform apply
}

func atDecision(m Model) bool { return m.screen == screenDecide }

func TestStopDuringApplyIsGracefulThenKeep(t *testing.T) {
	f := &applyRun{}
	m := newApplyModel(t, f)
	m, cmd := press(m, "q")
	if cmd != nil || !strings.Contains(m.View(), "press q again") {
		t.Fatal("first q must ask for confirmation")
	}
	m, cmd = press(m, "q")
	if cmd != nil || !m.stopping || !m.Running() {
		t.Fatal("second q during apply must stop gracefully and stay in the UI")
	}
	if v := m.View(); !strings.Contains(v, "stopping safely — letting Terraform finish in-flight changes…") || !strings.Contains(v, "Q force-kill") {
		t.Fatalf("run view must say it is stopping safely:\n%s", v)
	}
	m, _ = press(m, "q") // q again only repeats the hint: it never kills
	if !strings.Contains(m.View(), "press Q to force-kill") || m.job.ctx.Err() != nil {
		t.Fatal("q while stopping must not kill")
	}
	m = pump(t, m, atDecision)
	v := m.View()
	for _, w := range []string{"Apply stopped. 2 of 5 resources were created.", "module.site.aws_s3_bucket_policy.this", "Keep them, or destroy them? [keep / destroy] ›",
		"infra-pilot deploy shop", "infra-pilot destroy shop", "k keep", "d destroy (then type destroy)"} {
		if !strings.Contains(v, w) {
			t.Errorf("decision screen missing %q:\n%s", w, v)
		}
	}
	m, _ = press(m, "k")
	m = pump(t, m, finished)
	if g, killed, d := f.state(); !g || killed || d == nil || *d != pipeline.StopKeep {
		t.Fatalf("graceful=%v killed=%v decision=%v", g, killed, d)
	}
	if v := m.View(); !strings.Contains(v, "apply stopped — 2 of 5 resource(s) created and kept") {
		t.Fatalf("result must show the kept resources:\n%s", v)
	}
}

func TestDecisionDestroyNeedsTypedDestroy(t *testing.T) {
	f := &applyRun{}
	m := newApplyModel(t, f)
	m, _ = press(m, "q", "q")
	m = pump(t, m, atDecision)
	m, _ = press(m, "d")
	m = typeText(m, "yes")
	m, _ = press(m, "enter")
	if !atDecision(m) || !strings.Contains(m.View(), "type destroy to remove them") {
		t.Fatal("only a typed destroy confirms")
	}
	m, _ = press(m, "esc", "d")
	m = typeText(m, "destroy")
	m, _ = press(m, "enter")
	_ = pump(t, m, finished)
	if _, _, d := f.state(); d == nil || *d != pipeline.StopDestroy {
		t.Fatalf("typed destroy must destroy: %v", d)
	}
}

func TestForceKillAfterGracefulStop(t *testing.T) {
	f := &applyRun{}
	m := newApplyModel(t, f)
	m, _ = press(m, "q", "q")
	if !m.stopping {
		t.Fatal("must be stopping")
	}
	_, cmd := press(m, "Q")
	if cmd == nil || cmd() != tea.Quit() {
		t.Fatal("Q while stopping must force the stop and quit")
	}
	if !m.Wait(5 * time.Second) {
		t.Fatal("run did not stop")
	}
	if _, killed, d := f.state(); !killed || d != nil {
		t.Fatalf("Q must kill the run without a decision: killed=%v decision=%v", killed, d)
	}
}

func TestQuitAtDecisionKeeps(t *testing.T) {
	f := &applyRun{}
	m := newApplyModel(t, f)
	m, _ = press(m, "q", "q")
	m = pump(t, m, atDecision)
	_, cmd := press(m, "q", "q")
	if cmd == nil {
		t.Fatal("second q at the decision must quit")
	}
	if !m.Wait(5 * time.Second) {
		t.Fatal("run did not stop")
	}
	if _, _, d := f.state(); d == nil || *d != pipeline.StopKeep {
		t.Fatalf("quitting at the decision keeps (never destroys): %v", d)
	}
}

func TestTriageRunbookApproval(t *testing.T) {
	var mu sync.Mutex
	var got *bool
	var req Request
	run := func(ctx context.Context, r Request, h Hooks) (string, error) {
		mu.Lock()
		req = r
		mu.Unlock()
		h.Event(pipeline.Event{Kind: pipeline.EventStageBegin, Stage: pipeline.Stage{Name: "triage"}})
		h.Event(pipeline.Event{Kind: pipeline.EventStageEnd, Stage: pipeline.Stage{Name: "triage", Status: "ok", Detail: "ecs-scale-service"}})
		ok, _ := h.Approve(ctx, pipeline.ApprovalRequest{App: "shop", RunID: "triage-1", Environment: "dev", Target: "aws/serverless-container",
			Verb: approval.VerbRunbook, Summary: "\n  Runbook     ecs-scale-service (risk: approval) service=api count=1\n"})
		mu.Lock()
		got = &ok
		mu.Unlock()
		h.Event(pipeline.Event{Kind: pipeline.EventResult, RunID: "triage-1", Result: &pipeline.Result{RunID: "triage-1", RunKind: "triage", Outcome: "healed by ecs-scale-service"}})
		return "", nil
	}
	m := New(Options{Root: t.TempDir(), ConfigPath: "/p/infra-pilot.yaml", Runner: run, Open: func(string) error { return nil }})
	tm, _ := m.Update(appsMsg{apps: []App{{Name: "shop"}}})
	m = tm.(Model)
	if !strings.Contains(m.View(), "t triage") {
		t.Fatalf("home must offer triage:\n%s", m.View())
	}
	m, _ = press(m, "t")
	m = pump(t, m, atApproval)
	if req.Action != ActionTriage || req.Target != "shop" {
		t.Fatalf("request = %+v", req)
	}
	v := m.View()
	for _, want := range []string{"Approval required: RUN this runbook", "ecs-scale-service (risk: approval) service=api count=1", "a approve"} {
		if !strings.Contains(v, want) {
			t.Errorf("approval screen missing %q:\n%s", want, v)
		}
	}
	if strings.Contains(v, "blocking") {
		t.Errorf("a runbook approval has no plan checks to show:\n%s", v)
	}
	m, _ = press(m, "a")
	if !strings.Contains(m.View(), "Type yes and press Enter to run it") {
		t.Fatalf("confirm prompt expected:\n%s", m.View())
	}
	m = typeText(m, "yes")
	m, _ = press(m, "enter")
	m = pump(t, m, finished)
	mu.Lock()
	defer mu.Unlock()
	if got == nil || !*got || !strings.Contains(m.View(), "healed by ecs-scale-service") {
		t.Fatalf("approval %v; view:\n%s", got, m.View())
	}
}

// 14 Dec final runs: `deploy --config infra-pilot.final-runs.yaml` (emulator: false) showed LOCAL EMULATORS.
func TestSingleRunBadgeFollowsTheConfigTarget(t *testing.T) {
	m := Model{opt: Options{ConfigPath: "/p/infra-pilot.final-runs.yaml", AWSConfigPath: "/p/infra-pilot.aws.yaml", Single: true, RealAWS: true}}
	if b := m.modeBadge(false); !strings.Contains(b, "REAL AWS · infra-pilot.final-runs.yaml") {
		t.Fatalf("badge = %q", b)
	}
	m.opt.RealAWS = false
	if b := m.modeBadge(false); !strings.Contains(b, "LOCAL EMULATORS") {
		t.Fatalf("emulator config must keep the local badge: %q", b)
	}
	m.opt.Single, m.opt.RealAWS = false, true // the home screen keeps its a-key toggle
	if b := m.modeBadge(false); !strings.Contains(b, "LOCAL EMULATORS") {
		t.Fatalf("home badge = %q", b)
	}
}
