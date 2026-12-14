package main

import (
	"bytes"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"infra-pilot/internal/pipeline"
)

func TestUIConfigs(t *testing.T) {
	dir := t.TempDir()
	def, aws := filepath.Join(dir, defaultConfigName), filepath.Join(dir, awsConfigName)
	for _, f := range []string{def, aws} {
		if err := os.WriteFile(f, []byte("{}\n"), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	cases := []struct {
		name, config, wantDef, wantAWS string
		wantStart                      bool
	}{
		{"launcher default", def, def, aws, false},
		{"launcher --aws", aws, def, aws, true},
	}
	for _, c := range cases {
		d, a, start, err := uiConfigs(c.config)
		if err != nil || d != c.wantDef || a != c.wantAWS || start != c.wantStart {
			t.Errorf("%s: got (%s, %s, %v, %v)", c.name, d, a, start, err)
		}
	}
	if err := os.Remove(aws); err != nil {
		t.Fatal(err)
	}
	if _, a, start, _ := uiConfigs(def); a != "" || start {
		t.Errorf("no AWS config: aws=%q start=%v", a, start)
	}
}

func TestAfterFullScreenLeavesTheResultBox(t *testing.T) {
	var out bytes.Buffer
	res := &pipeline.Result{App: "shop", RunKind: "deploy", Outcome: "apply failed", Failed: "apply: Error: boom"}
	err := afterFullScreen(&out, res, errors.New("apply failed"), "/x/last.log", 0, true)
	if !errors.As(err, new(shownError)) {
		t.Fatalf("a failed run keeps exit code 1 without repeating the message: %v", err)
	}
	for _, w := range []string{"✗ shop: apply failed", "Failed    apply: Error: boom", "file:///x/last.log", "infra-pilot deploy shop --aws"} {
		if !strings.Contains(out.String(), w) {
			t.Errorf("missing %q:\n%s", w, out.String())
		}
	}
	out.Reset()
	if err := afterFullScreen(&out, &pipeline.Result{App: "shop", RunKind: "destroy", Outcome: "destroyed"}, nil, "", 0, false); err != nil || !strings.Contains(out.String(), "✓ shop destroyed") {
		t.Errorf("success: %v\n%s", err, out.String())
	}
	lastLog = ""
	plain := errors.New("no deploy spec for shop")
	if err := afterFullScreen(&out, nil, plain, "/x/last.log", 0, false); err != plain || lastLog != "/x/last.log" {
		t.Errorf("no run record: the plain error and its log link, got %v %q", err, lastLog)
	}
	lastLog = ""
}

// TestAfterFullScreenPrintsTheLogPath: the path of last.log stays in the scrollback after the
// UI closes (once: the failure box already links it).
func TestAfterFullScreenPrintsTheLogPath(t *testing.T) {
	var out bytes.Buffer
	ok := &pipeline.Result{App: "shop", RunKind: "deploy", Outcome: "deployed and healthy"}
	if err := afterFullScreen(&out, ok, nil, "/x y/last.log", 0, false); err != nil || !strings.Contains(out.String(), "Full log: file:///x%20y/last.log") {
		t.Errorf("success: %v\n%s", err, out.String())
	}
	out.Reset()
	failed := &pipeline.Result{App: "shop", RunKind: "deploy", Outcome: "apply failed", Failed: "apply: boom"}
	_ = afterFullScreen(&out, failed, errors.New("apply failed"), "/x/last.log", 0, false)
	if n := strings.Count(out.String(), "file:///x/last.log"); n != 1 {
		t.Errorf("failure: the log is linked once, got %d:\n%s", n, out.String())
	}
}

// TestPlanTextMatchesShow: the UI's plan fallback is `infra-pilot show --section plan`.
func TestPlanTextMatchesShow(t *testing.T) {
	root := project(t)
	cfg := filepath.Join(root, "infra-pilot.yaml")
	got, err := planText(cfg, "shop", "20261203T000000Z")
	if err != nil || !strings.Contains(got, "PLAN") {
		t.Fatalf("planText: %v\n%s", err, got)
	}
	cmd := rootCmd()
	var out bytes.Buffer
	cmd.SetOut(&out)
	cmd.SetArgs([]string{"show", "shop", "--config", cfg, "--section", "plan", "--run", "20261203T000000Z"})
	if err := cmd.Execute(); err != nil {
		t.Fatal(err)
	}
	if strings.TrimSpace(out.String()) != strings.TrimSpace(got) {
		t.Errorf("planText differs from show --section plan:\n%s\n---\n%s", got, out.String())
	}
	if _, err := planText(cfg, "shop", "missing"); err == nil {
		t.Error("a missing run is an error")
	}
}
