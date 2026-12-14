package trace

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

	"infra-pilot/internal/execx"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/prompts"
)

// runDir makes <root>/.infra-pilot/runs/shop/<id> like the pipeline does.
func runDir(t *testing.T, root, id string) string {
	t.Helper()
	d := filepath.Join(root, ".infra-pilot", "runs", "shop", id)
	if err := os.MkdirAll(d, 0o755); err != nil {
		t.Fatal(err)
	}
	return d
}

func read(t *testing.T, dir string) []Event {
	t.Helper()
	ev, err := Read(filepath.Join(dir, File))
	if err != nil {
		t.Fatal(err)
	}
	return ev
}

type fakeLLM struct {
	resp *llm.Response
	err  error
}

func (f *fakeLLM) Name() string { return "fake" }
func (f *fakeLLM) Complete(context.Context, llm.Request) (*llm.Response, error) {
	return f.resp, f.err
}

func TestBufferedEventsLandInFirstRunInOrder(t *testing.T) {
	root := t.TempDir()
	ctx, tr := With(context.Background())
	tr.StageStart("target") // before the run directory exists (target choice)
	tr.StageEnd("target", "ok", "aws:serverless-container", 5*time.Millisecond)
	dir := runDir(t, root, "20261204T100000Z")
	tr.Open(dir, "20261204T100000Z", "deploy")
	tr.StageStart("plan")
	if _, err := execx.Run(ctx, execx.Cmd{Name: "sh", Args: []string{"-c", "echo out; echo err >&2; exit 3"}, Dir: dir}); err == nil {
		t.Fatal("want exit error")
	}
	tr.StageEnd("plan", "ok", "", time.Second)
	tr.Outcome("20261204T100000Z", "deployed")
	tr.Close()

	ev := read(t, dir)
	var types []string
	for i, e := range ev {
		if e.Seq != i+1 {
			t.Fatalf("seq %d at line %d", e.Seq, i+1)
		}
		if e.TS.IsZero() {
			t.Fatalf("line %d without ts", i+1)
		}
		types = append(types, e.Type)
	}
	want := []string{RunStart, StageStart, StageEnd, StageStart, ToolCall, StageEnd, RunEnd}
	if strings.Join(types, ",") != strings.Join(want, ",") {
		t.Fatalf("types\n got %v\nwant %v", types, want)
	}
	tool := ev[4]
	if tool.Stage != "plan" || tool.Command != "sh" || *tool.ExitCode != 3 || *tool.OK || tool.StdoutBytes != 4 || tool.StderrBytes != 4 {
		t.Fatalf("tool call: %+v", tool)
	}
	if tool.Dir != filepath.Join(".infra-pilot", "runs", "shop", "20261204T100000Z") {
		t.Fatalf("dir should be relative to the project root: %q", tool.Dir)
	}
	if !strings.Contains(tool.Error, "exit 3") {
		t.Fatalf("error first line: %q", tool.Error)
	}
	if end := ev[len(ev)-1]; end.Outcome != "deployed" || end.RunID != "20261204T100000Z" {
		t.Fatalf("run.end: %+v", end)
	}
	if ev[0].TS.After(ev[1].TS) {
		t.Fatal("run.start must not be later than the buffered events")
	}
}

func TestConcurrentStagesKeepOneLinePerEvent(t *testing.T) {
	dir := runDir(t, t.TempDir(), "r1")
	_, tr := With(context.Background())
	tr.Open(dir, "r1", "deploy")
	var wg sync.WaitGroup
	for i := range 20 {
		wg.Add(1)
		go func() {
			defer wg.Done()
			name := fmt.Sprintf("s%d", i)
			tr.StageStart(name)
			for range 5 {
				tr.Tool(execx.Cmd{Name: "/usr/bin/terraform", Args: []string{"plan"}}, execx.Result{Duration: time.Millisecond}, nil)
			}
			tr.StageEnd(name, "ok", "", time.Millisecond)
		}()
	}
	wg.Wait()
	tr.Close()
	ev := read(t, dir)
	if len(ev) != 2+20*7 {
		t.Fatalf("want %d lines, got %d", 2+20*7, len(ev))
	}
	for i, e := range ev {
		if e.Seq != i+1 {
			t.Fatalf("line %d has seq %d", i+1, e.Seq)
		}
	}
	if ev[0].Type != RunStart || ev[len(ev)-1].Type != RunEnd {
		t.Fatal("run.start first, run.end last")
	}
}

func TestModelCallsAreTracedAndRedacted(t *testing.T) {
	dir := runDir(t, t.TempDir(), "r1")
	ctx, tr := With(context.Background())
	tr.full = true
	tr.Open(dir, "r1", "deploy")
	tr.StageStart("generate")
	ok := Model(&fakeLLM{resp: &llm.Response{JSON: json.RawMessage(`{"main_tf":"password = \"hunter2\""}`), Provider: "claude-code",
		Model: "claude-opus-5-5", InputTokens: 1200, OutputTokens: 300, CostUSD: 0.05, Duration: 2 * time.Second}}, "high")
	if _, err := ok.Complete(ctx, llm.Request{System: prompts.Generate + "\n\nrules", Prompt: "db_password=hunter2 key AKIAIOSFODNN7EXAMPLE " + strings.Repeat("x", 1000)}); err != nil {
		t.Fatal(err)
	}
	bad := Model(&fakeLLM{err: errors.New("gateway down\nmore")}, "high")
	if _, err := bad.Complete(ctx, llm.Request{System: prompts.Repair + "\n# Original instructions\n" + prompts.Generate, Effort: "medium"}); err == nil {
		t.Fatal("want error")
	}
	tr.Close()

	raw, _ := os.ReadFile(filepath.Join(dir, File))
	for _, secret := range []string{"hunter2", "AKIAIOSFODNN7EXAMPLE"} {
		if strings.Contains(string(raw), secret) {
			t.Fatalf("secret %q in trace:\n%s", secret, raw)
		}
	}
	ev := read(t, dir)
	m := ev[2]
	if m.Type != ModelCall || m.Purpose != "generate" || m.Stage != "generate" || m.Effort != "high" || m.Model != "claude-opus-5-5" ||
		m.InputTokens != 1200 || m.OutputTokens != 300 || m.CostUSD != 0.05 || m.DurationMS != 2000 || !*m.OK {
		t.Fatalf("model call: %+v", m)
	}
	if n := len([]rune(m.Prompt)); n > summaryLen+1 {
		t.Fatalf("prompt summary not truncated: %d chars", n)
	}
	f := ev[3]
	if f.Purpose != "repair" || f.Effort != "medium" || *f.OK || f.Error != "gateway down" {
		t.Fatalf("failed call: %+v", f)
	}
	full, err := os.ReadFile(filepath.Join(dir, "trace", fmt.Sprintf("%04d-prompt.txt", m.Seq)))
	if err != nil || strings.Contains(string(full), "hunter2") || !strings.Contains(string(full), "# System") {
		t.Fatalf("full prompt: %v\n%.200s", err, full)
	}
	if resp, err := os.ReadFile(filepath.Join(dir, "trace", fmt.Sprintf("%04d-response.json", m.Seq))); err != nil || strings.Contains(string(resp), "hunter2") {
		t.Fatalf("full response: %v %s", err, resp)
	}
}

func TestModelWithoutTracerPassesThrough(t *testing.T) {
	p := Model(&fakeLLM{resp: &llm.Response{Model: "m"}}, "")
	if Model(p, "") != p {
		t.Fatal("wrapping twice must be a no-op")
	}
	if r, err := p.Complete(context.Background(), llm.Request{}); err != nil || r.Model != "m" {
		t.Fatalf("%v %v", r, err)
	}
}

func TestPurpose(t *testing.T) {
	cases := map[string]string{
		prompts.Spec: "spec", prompts.Generate + "x": "generate", prompts.Repair + prompts.Generate: "repair",
		prompts.Remediate + prompts.Generate: "remediate", prompts.Review: "review", prompts.Diagnose: "diagnose",
		prompts.Target: "target", prompts.Dockerfile: "dockerfile", prompts.Triage: "triage",
		"Distil reusable lessons from this run": "learn", "hello": "other",
	}
	for sys, want := range cases {
		if got := purpose(sys); got != want {
			t.Errorf("purpose(%.40q) = %s, want %s", sys, got, want)
		}
	}
}

func TestToolArgsRedactedAndCollapsed(t *testing.T) {
	got := redactArgs([]string{"apply", "-var=db_password=s3cret", "--token", "abc123", "https://user:pw@host/x", strings.Repeat("a", 500)})
	s := strings.Join(got, " ")
	for _, secret := range []string{"s3cret", "abc123", "user:pw"} {
		if strings.Contains(s, secret) {
			t.Fatalf("secret %q in %v", secret, got)
		}
	}
	if !strings.Contains(got[5], "(500 chars)") || len(got[5]) > 200 {
		t.Fatalf("long arg not collapsed: %q", got[5])
	}
	many := redactArgs(make([]string, 40))
	if len(many) != maxArgs+1 || many[maxArgs] != "…(+16 args)" {
		t.Fatalf("many args: %d %q", len(many), many[len(many)-1])
	}
}

func TestApprovalFixRoundAndRunSwitch(t *testing.T) {
	root := t.TempDir()
	d1, d2 := runDir(t, root, "r1"), runDir(t, root, "r2")
	_, tr := With(context.Background())
	tr.Open(d1, "r1", "deploy")
	tr.Approval("terminal", "neville", "approved", "plan abc")
	tr.Outcome("r1", "failed: health")
	tr.FixRound(1, 3, "db password=x wrong")
	tr.Open(d2, "r2", "deploy") // self-healing round: a new run
	tr.Approval("auto-fix", "infra-pilot", "approved", "")
	tr.Close()
	tr.Close() // idempotent

	e1, e2 := read(t, d1), read(t, d2)
	if len(e1) != 4 || e1[1].Type != Approval || e1[1].Method != "terminal" || e1[1].Approver != "neville" || e1[1].Decision != "approved" {
		t.Fatalf("run 1: %+v", e1)
	}
	if e1[2].Type != FixRound || e1[2].Round != 1 || e1[2].Max != 3 || strings.Contains(e1[2].Detail, "=x") {
		t.Fatalf("fix round: %+v", e1[2])
	}
	if e1[3].Type != RunEnd || e1[3].Outcome != "failed: health" {
		t.Fatalf("run 1 end: %+v", e1[3])
	}
	if len(e2) != 3 || e2[0].RunID != "r2" || e2[1].Method != "auto-fix" || e2[0].Seq != 1 {
		t.Fatalf("run 2: %+v", e2)
	}
}

func TestNilTracerAndUnwritableDirNeverFail(t *testing.T) {
	var tr *Tracer
	tr.Open("/nonexistent", "x", "deploy")
	tr.StageStart("a")
	tr.StageEnd("a", "ok", "", 0)
	tr.Approval("", "", "approved", "")
	tr.FixRound(1, 1, "")
	tr.Tool(execx.Cmd{Name: "x"}, execx.Result{}, nil)
	tr.Outcome("x", "y")
	tr.Close()
	if From(context.Background()) != nil {
		t.Fatal("no tracer in a plain context")
	}
	_, t2 := With(context.Background())
	t2.Open(filepath.Join(t.TempDir(), "missing", "dir"), "x", "deploy") // cannot create: stays buffered
	t2.StageStart("a")
	t2.Close()
}

func TestAlertIsRecordedAndRedacted(t *testing.T) {
	d := runDir(t, t.TempDir(), "watch-1")
	_, tr := With(context.Background())
	tr.Open(d, "watch-1", "watch")
	tr.Alert("shop-web-target-5xx", "ALARM", "web", "Threshold Crossed: password=hunter2 in logs")
	tr.Close()
	e := read(t, d)
	if len(e) != 3 || e[1].Type != Alert || e[1].Alarm != "shop-web-target-5xx" || e[1].Status != "ALARM" || e[1].Service != "web" {
		t.Fatalf("alert: %+v", e)
	}
	if strings.Contains(e[1].Detail, "hunter2") {
		t.Fatalf("reason must be redacted: %q", e[1].Detail)
	}
}

// TestToolAtKeepsTheFinishTime: a command recorded after its parallel section keeps the time it
// finished (Tool stamps now).
func TestToolAtKeepsTheFinishTime(t *testing.T) {
	tr := newTracer()
	at := time.Date(2026, 12, 14, 9, 0, 0, 0, time.UTC)
	tr.ToolAt(at, execx.Cmd{Name: "aws"}, execx.Result{}, nil)
	tr.Tool(execx.Cmd{Name: "kubectl"}, execx.Result{}, nil)
	if len(tr.pending) != 2 || !tr.pending[0].TS.Equal(at) || tr.pending[1].TS.IsZero() || tr.pending[1].TS.Equal(at) {
		t.Fatalf("pending events: %+v", tr.pending)
	}
}
