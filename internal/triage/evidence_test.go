package triage

import (
	"bytes"
	"context"
	"errors"
	"math/rand/v2"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"

	"gopkg.in/yaml.v3"

	"infra-pilot/internal/execx"
	"infra-pilot/internal/health"
	"infra-pilot/internal/runbook"
	"infra-pilot/internal/spec"
)

// jitterCLI answers from recorded rules after a short, varying delay (so parallel commands finish
// in a different order on every run) and records the highest number of commands running at once.
type jitterCLI struct {
	rules         []struct{ Match, Stdout, Error string }
	mu            sync.Mutex
	running, peak int
	n             int
	random        bool // a random delay (0-5 ms) instead of the fixed pattern
}

func (f *jitterCLI) run(_ context.Context, c execx.Cmd) (execx.Result, error) {
	f.mu.Lock()
	f.running++
	f.peak = max(f.peak, f.running)
	f.n++
	delay := time.Duration((f.n*7919)%5) * time.Millisecond
	if f.random {
		delay = time.Duration(rand.IntN(5000)) * time.Microsecond
	}
	f.mu.Unlock()
	defer func() { f.mu.Lock(); f.running--; f.mu.Unlock() }()
	time.Sleep(delay)
	line := c.Name + " " + strings.Join(c.Args, " ")
	for _, r := range f.rules {
		if strings.Contains(line, r.Match) {
			if r.Error != "" {
				return execx.Result{}, errors.New(r.Error)
			}
			return execx.Result{Stdout: r.Stdout}, nil
		}
	}
	return execx.Result{}, errors.New(c.Name + ": no recorded output (not found)")
}

// TestEvidenceParallelMatchesSequential: the LLM-stack fixture (ECS service, task definition,
// stopped tasks, logs, metrics and load balancer sections) gives the same evidence whether its
// commands run one at a time or in parallel (PERF-10), and never more than evidenceParallel at once.
func TestEvidenceParallelMatchesSequential(t *testing.T) {
	raw, err := os.ReadFile(filepath.Join("..", "..", "evals", "triage", "09-model-slow.yaml"))
	if err != nil {
		t.Fatal(err)
	}
	var x struct {
		Spec   spec.Spec      `yaml:"spec"`
		Checks []health.Check `yaml:"checks"`
		CLI    []struct{ Match, Stdout, Error string }
	}
	if err := yaml.Unmarshal(raw, &x); err != nil {
		t.Fatal(err)
	}
	collect := func(limit int) (string, *jitterCLI) {
		cli := &jitterCLI{rules: x.CLI}
		tr := &Triage{App: x.Spec.App, Spec: &x.Spec, Exec: &runbook.Exec{Run: cli.run, Region: "us-east-1", Cluster: x.Spec.App, App: x.Spec.App},
			Now: func() time.Time { return time.Date(2026, 12, 6, 9, 0, 0, 0, time.UTC) }}
		ctx := withLimit(context.Background(), limit) // an outer limit is kept by the inner sections
		return tr.collect(ctx, failingServices(&x.Spec, x.Checks)), cli
	}
	want, seq := collect(1)
	if seq.peak != 1 || !strings.Contains(want, "### Load balancer metrics for") || !strings.Contains(want, "### Recently stopped tasks") {
		t.Fatalf("sequential reference: peak %d, evidence:\n%s", seq.peak, want)
	}
	for i := range 5 {
		got, cli := collect(evidenceParallel)
		if got != want {
			t.Fatalf("run %d: parallel evidence differs from sequential\n--- got\n%s\n--- want\n%s", i, got, want)
		}
		if cli.peak < 2 || cli.peak > evidenceParallel || cli.n != seq.n {
			t.Fatalf("run %d: peak %d commands at once (limit %d), %d commands (sequential %d)", i, cli.peak, evidenceParallel, cli.n, seq.n)
		}
	}
}

func TestAcquireWithoutLimitAndOnDoneContext(t *testing.T) {
	acquire(context.Background())() // no limit: no wait
	ctx, cancel := context.WithCancel(withLimit(context.Background(), 1))
	release := acquire(ctx)
	cancel()
	acquire(ctx)() // full, but ctx is done: returns instead of blocking
	release()
}

// TestEvidenceActionsLogDeterministic: with a random delay on every command (so the parallel
// commands finish in a different order each run), actions.log reads the same on every run (A2):
// each parallel branch logs into its own buffer, flushed in the fixed branch order. Only the
// per-line timestamp (the time each line was written) may differ.
func TestEvidenceActionsLogDeterministic(t *testing.T) {
	raw, err := os.ReadFile(filepath.Join("..", "..", "evals", "triage", "09-model-slow.yaml"))
	if err != nil {
		t.Fatal(err)
	}
	var x struct {
		Spec   spec.Spec      `yaml:"spec"`
		Checks []health.Check `yaml:"checks"`
		CLI    []struct{ Match, Stdout, Error string }
	}
	if err := yaml.Unmarshal(raw, &x); err != nil {
		t.Fatal(err)
	}
	collect := func() (string, string, int) {
		cli := &jitterCLI{rules: x.CLI, random: true}
		var log bytes.Buffer
		tr := &Triage{App: x.Spec.App, Spec: &x.Spec, Exec: &runbook.Exec{Run: cli.run, Region: "us-east-1", Cluster: x.Spec.App, App: x.Spec.App, Log: &log},
			Now: func() time.Time { return time.Date(2026, 12, 6, 9, 0, 0, 0, time.UTC) }}
		ev := tr.collect(context.Background(), failingServices(&x.Spec, x.Checks))
		return ev, log.String(), cli.n
	}
	stamp := func(l string) string { // drop the RFC 3339 time each line starts with
		if _, rest, ok := strings.Cut(l, " "); ok {
			if _, err := time.Parse(time.RFC3339, l[:strings.Index(l, " ")]); err == nil {
				return rest
			}
		}
		t.Fatalf("actions.log line without a timestamp: %q", l)
		return ""
	}
	norm := func(log string) string {
		var out []string
		for _, l := range strings.Split(strings.TrimRight(log, "\n"), "\n") {
			out = append(out, stamp(l))
		}
		return strings.Join(out, "\n")
	}
	wantEv, wantLog, n := collect()
	want := norm(wantLog)
	if got := strings.Count(want, "\n$ ") + 1; got != n || !strings.HasPrefix(want, "$ aws ecs describe-services") {
		t.Fatalf("reference actions.log has %d commands, runner saw %d:\n%s", got, n, want)
	}
	for i := range 20 {
		ev, log, _ := collect()
		if ev != wantEv {
			t.Fatalf("run %d: evidence differs", i)
		}
		if got := norm(log); got != want {
			t.Fatalf("run %d: actions.log differs\n--- got\n%s\n--- want\n%s", i, got, want)
		}
	}
	// Every command is followed by its own result line, never by another command's.
	lines := strings.Split(want, "\n")
	for i, l := range lines {
		if strings.HasPrefix(l, "$ ") && (i+1 == len(lines) || !strings.HasPrefix(lines[i+1], "  -> ")) {
			t.Fatalf("line %d: command not followed by its result:\n%s", i+1, want)
		}
	}
}

// TestParallelFlushesBranchesInOrder: the trace events (command observer) and log lines of
// parallel branches, nested or not, are passed on in branch order, not finishing order.
func TestParallelFlushesBranchesInOrder(t *testing.T) {
	for range 20 {
		var got []string
		var mu sync.Mutex
		ctx := execx.WithObserver(context.Background(), func(c execx.Cmd, _ execx.Result, _ error) {
			mu.Lock()
			got = append(got, c.Name)
			mu.Unlock()
		})
		var log bytes.Buffer
		tr := &Triage{Exec: &runbook.Exec{Log: &log}}
		cmd := func(ctx context.Context, name string) {
			time.Sleep(time.Duration(rand.IntN(3000)) * time.Microsecond)
			execx.ObserverFrom(ctx)(execx.Cmd{Name: name}, execx.Result{}, nil)
			_, _ = tr.exec(ctx).Log.Write([]byte(name + "\n"))
		}
		tr.parallel(ctx,
			func(ctx context.Context) { cmd(ctx, "a") },
			func(ctx context.Context) {
				cmd(ctx, "b")
				tr.parallel(ctx, func(ctx context.Context) { cmd(ctx, "c") }, func(ctx context.Context) { cmd(ctx, "d") })
				cmd(ctx, "e")
			},
			func(ctx context.Context) { cmd(ctx, "f") },
		)
		if strings.Join(got, "") != "abcdef" || log.String() != "a\nb\nc\nd\ne\nf\n" {
			t.Fatalf("observer %v, log %q: want branch order abcdef", got, log.String())
		}
	}
}

// TestPartialFailureNote: errors on a share of the requests with every target healthy get a note
// on how to attribute them to tasks; total failures, unhealthy targets, a single target or tiny
// traffic do not.
func TestPartialFailureNote(t *testing.T) {
	got := albSummary{healthy: 3, targets: 3, requests: 3035, errors: 1012}.partialFailure("/ecs/cart/api")
	for _, want := range []string{"1012 of 3035 requests (33%)", "all 3 targets are healthy", "about 1 in 3 requests",
		"logs filter-log-events --log-group-name /ecs/cart/api", "logStreamName"} {
		if !strings.Contains(got, want) {
			t.Errorf("note lacks %q:\n%s", want, got)
		}
	}
	for name, a := range map[string]albSummary{
		"all fail":       {healthy: 3, targets: 3, requests: 3000, errors: 2990},
		"unhealthy":      {healthy: 2, targets: 3, requests: 3000, errors: 1000},
		"one target":     {healthy: 1, targets: 1, requests: 3000, errors: 1000},
		"tiny traffic":   {healthy: 2, targets: 2, requests: 40, errors: 10},
		"no errors":      {healthy: 2, targets: 2, requests: 3000},
		"few errors":     {healthy: 2, targets: 2, requests: 3000, errors: 30},
		"no data at all": {},
	} {
		if n := a.partialFailure("/ecs/x/y"); n != "" {
			t.Errorf("%s: unexpected note %q", name, n)
		}
	}
}
