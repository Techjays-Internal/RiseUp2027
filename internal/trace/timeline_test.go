package trace

import (
	"bytes"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestTimelineAndTotals(t *testing.T) {
	t0 := time.Date(2026, 12, 4, 10, 0, 0, 0, time.UTC)
	yes, no, code := true, false, 1
	ev := []Event{
		{TS: t0, Seq: 1, Type: RunStart, RunID: "r1", RunKind: "deploy"},
		{TS: t0.Add(time.Second), Seq: 2, Type: StageStart, Stage: "generate"},
		{TS: t0.Add(40 * time.Second), Seq: 3, Type: ModelCall, Stage: "generate", Purpose: "generate", Provider: "claude-code", Model: "claude-opus-5-5", InputTokens: 1000, OutputTokens: 200, CostUSD: 0.25, DurationMS: 39000, OK: &yes},
		{TS: t0.Add(50 * time.Second), Seq: 4, Type: ToolCall, Stage: "static", Command: "checkov", Args: []string{"-d", "."}, DurationMS: 9000, OK: &no, ExitCode: &code},
		{TS: t0.Add(55 * time.Second), Seq: 5, Type: Alert, Alarm: "shop-web-target-5xx", Status: "ALARM", Service: "web"},
		{TS: t0.Add(60 * time.Second), Seq: 5, Type: Approval, Method: "terminal", Approver: "neville", Decision: "approved"},
		{TS: t0.Add(90 * time.Second), Seq: 6, Type: RunEnd, RunID: "r1", Outcome: "deployed", DurationMS: 90000},
	}
	var b bytes.Buffer
	Timeline(&b, ev)
	out := b.String()
	for _, want := range []string{"+TIME", "deploy run r1", "generate claude-code/claude-opus-5-5 1000→200 tok $0.2500", "39.0s",
		"checkov -d . [exit 1]", "approved by neville (terminal)", "shop-web-target-5xx → ALARM (web)", "outcome: deployed", "+1m30s",
		"Model calls 1 · tool calls 1 · tokens 1000 in / 200 out · AI cost $0.2500 · wall time 1m30s"} {
		if !strings.Contains(out, want) {
			t.Errorf("want %q in:\n%s", want, out)
		}
	}
	b.Reset()
	Timeline(&b, nil)
	if !strings.Contains(b.String(), "empty trace") {
		t.Fatal(b.String())
	}
}

func TestLatestPicksMostRecentTrace(t *testing.T) {
	runs := t.TempDir()
	for i, id := range []string{"20261204T100000Z", "triage-20261204T090000Z", "no-trace"} {
		d := filepath.Join(runs, id)
		_ = os.MkdirAll(d, 0o755)
		if id == "no-trace" {
			continue
		}
		p := filepath.Join(d, File)
		_ = os.WriteFile(p, []byte("{}\n"), 0o644)
		mt := time.Now().Add(time.Duration(i) * time.Minute)
		_ = os.Chtimes(p, mt, mt)
	}
	if got := filepath.Base(Latest(runs)); got != "triage-20261204T090000Z" {
		t.Fatalf("latest = %s", got)
	}
	if Latest(filepath.Join(runs, "none")) != "" {
		t.Fatal("no runs dir: empty")
	}
}
