package main

import (
	"bytes"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func runTrace(t *testing.T, root string, args ...string) (string, error) {
	t.Helper()
	cmd := rootCmd()
	var out bytes.Buffer
	cmd.SetOut(&out)
	cmd.SetErr(&out)
	cmd.SetArgs(append([]string{"trace", "--config", filepath.Join(root, "infra-pilot.yaml"), "--app", "shop"}, args...))
	err := cmd.Execute()
	return out.String(), err
}

func TestTraceCommand(t *testing.T) {
	root := project(t)
	if _, err := runTrace(t, root); err == nil || !strings.Contains(err.Error(), "no traced runs") {
		t.Fatalf("no trace yet: %v", err)
	}
	lines := `{"ts":"2026-12-04T10:00:00Z","seq":1,"type":"run.start","run_id":"20261203T000000Z","run_kind":"deploy"}
{"ts":"2026-12-04T10:00:05Z","seq":2,"type":"model.call","stage":"generate","provider":"claude-code","model":"claude-opus-5-5","purpose":"generate","input_tokens":900,"output_tokens":100,"cost_usd":0.1,"duration_ms":5000,"ok":true}
{"ts":"2026-12-04T10:00:09Z","seq":3,"type":"tool.call","stage":"plan","command":"terraform","args":["plan","-out=plan.bin"],"duration_ms":4000,"exit_code":0,"ok":true}
{"ts":"2026-12-04T10:00:10Z","seq":4,"type":"run.end","run_id":"20261203T000000Z","outcome":"awaiting approval","duration_ms":10000}
`
	if err := os.WriteFile(filepath.Join(root, ".infra-pilot/runs/shop/20261203T000000Z/trace.jsonl"), []byte(lines), 0o644); err != nil {
		t.Fatal(err)
	}
	out, err := runTrace(t, root)
	if err != nil {
		t.Fatal(err)
	}
	for _, want := range []string{"Trace 20261203T000000Z", "terraform plan -out=plan.bin", "outcome: awaiting approval",
		"Model calls 1 · tool calls 1 · tokens 900 in / 100 out · AI cost $0.1000 · wall time 10.0s"} {
		if !strings.Contains(out, want) {
			t.Errorf("want %q in:\n%s", want, out)
		}
	}
	if out, err := runTrace(t, root, "--run", "20261203T000000Z", "--json"); err != nil || out != lines {
		t.Fatalf("--json must print the raw lines: %v\n%s", err, out)
	}
	if _, err := runTrace(t, root, "--run", "nope"); err == nil {
		t.Fatal("unknown run: want error")
	}
}
