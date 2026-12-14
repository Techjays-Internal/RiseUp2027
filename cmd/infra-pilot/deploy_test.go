package main

import (
	"bytes"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/config"
)

func fakeTTY(t *testing.T, in, out bool) {
	t.Helper()
	oldIn, oldOut := stdinTTY, stdoutTTY
	stdinTTY, stdoutTTY = func() bool { return in }, func() bool { return out }
	t.Cleanup(func() { stdinTTY, stdoutTTY = oldIn, oldOut })
}

// TestFullScreenOnlyOnInteractiveTerminal: deploy, apply and destroy open the full-screen UI
// only on a terminal (stdin and stdout), never with --plain, INFRA_PILOT_PLAIN, --verbose,
// delegated approval, TERM=dumb or pull-request approval.
func TestFullScreenOnlyOnInteractiveTerminal(t *testing.T) {
	root := project(t)
	cfg := filepath.Join(root, "infra-pilot.yaml")
	prCfg := filepath.Join(root, "pr.yaml")
	if err := os.WriteFile(prCfg, []byte("llm: { provider: claude-code }\napproval: { mode: pr }\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	for _, k := range []string{"INFRA_PILOT_PLAIN", approval.DelegatedEnv} {
		t.Setenv(k, "")
	}
	t.Setenv("TERM", "xterm-256color")
	cases := []struct {
		name    string
		in, out bool
		o       opts
		env     map[string]string
		want    bool
	}{
		{"terminal", true, true, opts{app: "shop"}, nil, true},
		{"repository path", true, true, opts{repo: "../x"}, nil, true},
		{"--plain", true, true, opts{app: "shop", plain: true}, nil, false},
		{"--verbose", true, true, opts{app: "shop", verbose: true}, nil, false},
		{"INFRA_PILOT_PLAIN=1", true, true, opts{app: "shop"}, map[string]string{"INFRA_PILOT_PLAIN": "1"}, false},
		{"INFRA_PILOT_PLAIN=0", true, true, opts{app: "shop"}, map[string]string{"INFRA_PILOT_PLAIN": "0"}, true},
		{"delegated", true, true, opts{app: "shop"}, map[string]string{approval.DelegatedEnv: "approved-by-test"}, false},
		{"TERM=dumb", true, true, opts{app: "shop"}, map[string]string{"TERM": "dumb"}, false},
		{"stdout piped", true, false, opts{app: "shop"}, nil, false},
		{"stdin piped", false, true, opts{app: "shop"}, nil, false},
		{"no app", true, true, opts{}, nil, false},
		{"pr mode", true, true, opts{app: "shop", configPath: prCfg}, nil, false},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			fakeTTY(t, c.in, c.out)
			for k, v := range c.env {
				t.Setenv(k, v)
			}
			o := c.o
			if o.configPath == "" {
				o.configPath = cfg
			}
			if got := o.fullScreen(); got != c.want {
				t.Errorf("fullScreen = %v, want %v", got, c.want)
			}
		})
	}
}

// TestPlainDeployFallsBackWhenNotATerminal runs `apply` through the real command with stdin and
// stdout not being terminals: it must not start the UI, and the error is the usual one line.
func TestPlainDeployFallsBackWhenNotATerminal(t *testing.T) {
	root := project(t)
	fakeTTY(t, false, false)
	cmd := rootCmd()
	var out bytes.Buffer
	cmd.SetOut(&out)
	cmd.SetErr(&out)
	cmd.SetArgs([]string{"apply", "shop", "--config", filepath.Join(root, "infra-pilot.yaml"), "--run", "missing"})
	err := cmd.Execute()
	if err == nil || errors.As(err, new(shownError)) || strings.Contains(out.String(), "\x1b[") {
		t.Fatalf("plain error expected, got %v\n%q", err, out.String())
	}
}

func TestDisplay(t *testing.T) {
	var buf bytes.Buffer
	if d := display(&buf, false); d.Color || d.Live || !d.Phases {
		t.Errorf("not a terminal: plain phase lines, got %+v", d)
	}
	if d := display(&buf, true); d.Phases || d.Live {
		t.Errorf("--verbose: one line per stage, got %+v", d)
	}
}

func TestConcludePrintsResultBox(t *testing.T) {
	root := project(t)
	o := &opts{configPath: filepath.Join(root, "infra-pilot.yaml"), app: "shop", verbose: true}
	cmd := rootCmd()
	var out bytes.Buffer
	cmd.SetOut(&out)
	p, _, err := o.pipeline(cmd)
	if err != nil {
		t.Fatal(err)
	}
	r, err := p.LoadRun("")
	if err != nil {
		t.Fatal(err)
	}
	r.Outcome = "not approved: approval declined"
	err = conclude(cmd, o, p, r, r.Started, errors.New("not approved: approval declined"))
	if !errors.As(err, new(shownError)) || !strings.Contains(out.String(), "– shop: not approved, nothing was changed") || !strings.Contains(out.String(), "infra-pilot apply shop") {
		t.Errorf("declined: %v\n%s", err, out.String())
	}
	out.Reset()
	r.Outcome = "awaiting approval"
	if err := conclude(cmd, o, p, r, r.Started, nil); err != nil || out.Len() != 0 {
		t.Errorf("a plan waiting for approval elsewhere has no result box: %v %q", err, out.String())
	}
	if err := conclude(cmd, o, nil, nil, r.Started, errors.New("x")); err == nil || errors.As(err, new(shownError)) {
		t.Errorf("no run: the plain error, got %v", err)
	}
}

// UNUSED-03: expired risk-register entries are named before the gates run; none, no output.
func TestWarnExpiredRisks(t *testing.T) {
	c := &config.Config{AcceptedRisks: []config.AcceptedRisk{
		{IDs: []string{"CKV_AWS_1"}, Environments: []string{"dev"}, Owner: "platform", Expires: "2026-12-31", Reason: "r"},
		{IDs: []string{"CKV_AWS_2"}, Environments: []string{"dev"}, Reason: "r"},
	}}
	var b bytes.Buffer
	warnExpiredRisks(&b, c, time.Date(2026, 12, 31, 12, 0, 0, 0, time.UTC))
	if b.Len() != 0 {
		t.Fatalf("the expiry day still applies: %q", b.String())
	}
	warnExpiredRisks(&b, c, time.Date(2027, 1, 1, 0, 0, 0, 0, time.UTC))
	if got := b.String(); strings.Count(got, "warning:") != 1 || !strings.Contains(got, "accepted_risks[0] [CKV_AWS_1] (owner platform) expired on 2026-12-31") {
		t.Fatalf("warning = %q", got)
	}
}
