package main

import (
	"bytes"
	"context"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"testing"
	"time"

	"github.com/spf13/cobra"

	"infra-pilot/internal/alerts"
	"infra-pilot/internal/approval"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/operator"
	"infra-pilot/internal/pipeline"
	"infra-pilot/internal/trace"
	"infra-pilot/internal/triage"
)

// fakeAlarms answers the alarm source's AWS CLI calls with one alarm in the given state.
func fakeAlarms(state *string, calls *[]string) func(context.Context, execx.Cmd) (execx.Result, error) {
	return func(_ context.Context, c execx.Cmd) (execx.Result, error) {
		*calls = append(*calls, strings.Join(c.Args[:2], " "))
		switch c.Args[1] {
		case "describe-alarms":
			return execx.Result{Stdout: `{"MetricAlarms":[{"AlarmName":"shop-web-healthy-hosts","AlarmArn":"arn:aws:cloudwatch:us-east-1:1:alarm:shop-web-healthy-hosts",
				"StateValue":"` + *state + `","StateReason":"Threshold Crossed","MetricName":"HealthyHostCount"}]}`}, nil
		case "list-tags-for-resource":
			return execx.Result{Stdout: `{"Tags":[{"Key":"app","Value":"shop"},{"Key":"service","Value":"web"}]}`}, nil
		}
		return execx.Result{}, errors.New("unexpected call")
	}
}

// watchProject is the test project with a valid AWS ECS spec (one public service).
func watchProject(t *testing.T, cloud string) string {
	t.Helper()
	// Hermetic: no `terraform output` (state read) and no egress-IP lookup in watch tests.
	operatorCIDRs = func(*pipeline.P, context.Context) ([]string, string, error) {
		return nil, "", errors.New("not deployed")
	}
	t.Cleanup(func() { operatorCIDRs = (*pipeline.P).OperatorCIDRs })
	root := project(t)
	s := "apiVersion: infra-pilot/v1\napp: shop\nenvironment: dev\ntarget: { cloud: " + cloud + ", runtime: serverless-container }\n" +
		"services:\n  - { name: web, image: nginx, port: 80, cpu: 256, memory: 512, replicas: 1, public: true }\n"
	if err := os.WriteFile(filepath.Join(root, "deployments/shop/deploy.yaml"), []byte(s), 0o644); err != nil {
		t.Fatal(err)
	}
	return root
}

func runWatch(t *testing.T, root string, args ...string) (string, error) {
	t.Helper()
	ctx, tr := trace.With(context.Background())
	defer tr.Close()
	cmd := rootCmd()
	var out bytes.Buffer
	cmd.SetOut(&out)
	cmd.SetErr(&out)
	cmd.SetArgs(append([]string{"watch", "--config", filepath.Join(root, "infra-pilot.yaml")}, args...))
	err := cmd.ExecuteContext(ctx)
	return out.String(), err
}

func TestWatchAlarmTriggersTriageOncePerEntry(t *testing.T) {
	root := watchProject(t, "aws")
	state, calls := "OK", []string{}
	triaged := 0
	alarmRunner, triageForAlarm = fakeAlarms(&state, &calls), func(_ *cobra.Command, o *opts, fired []alerts.Alarm) error {
		triaged++
		if o.app != "shop" {
			t.Errorf("triage of %q", o.app)
		}
		if len(fired) != 1 || fired[0].Name != "shop-web-healthy-hosts" || fired[0].State != "ALARM" || fired[0].Metric != "HealthyHostCount" {
			t.Errorf("the fired alarm must be passed to triage: %+v", fired)
		}
		return nil
	}
	defer func() { alarmRunner, triageForAlarm = nil, runTriage }()

	if out, err := runWatch(t, root, "shop", "--once"); err != nil || triaged != 0 {
		t.Fatalf("OK: no triage: %v %d\n%s", err, triaged, out)
	}
	state = "ALARM"
	out, err := runWatch(t, root, "shop", "--once")
	if err != nil || triaged != 1 {
		t.Fatalf("OK → ALARM must start one triage: %v %d\n%s", err, triaged, out)
	}
	for _, want := range []string{"Watching the CloudWatch alarms of shop", "⚠ ALARM shop-web-healthy-hosts (service web, metric HealthyHostCount)", "starting triage of shop"} {
		if !strings.Contains(out, want) {
			t.Errorf("want %q in:\n%s", want, out)
		}
	}
	if _, err := runWatch(t, root, "shop", "--once"); err != nil || triaged != 1 {
		t.Fatalf("still in ALARM: no second triage (%v, %d)", err, triaged)
	}
	for _, c := range calls {
		if c != "cloudwatch describe-alarms" && c != "cloudwatch list-tags-for-resource" {
			t.Fatalf("non read-only call %q", c)
		}
	}
	// The alarm is recorded in the watch's trace.
	runs := filepath.Join(root, ".infra-pilot", "runs", "shop")
	dirs, _ := filepath.Glob(filepath.Join(runs, "watch-*"))
	if len(dirs) != 1 {
		t.Fatalf("one watch run directory expected: %v", dirs)
	}
	events, err := trace.Read(filepath.Join(dirs[0], trace.File))
	if err != nil {
		t.Fatal(err)
	}
	found := false
	for _, e := range events {
		if e.Type == trace.Alert && e.Alarm == "shop-web-healthy-hosts" && e.Status == "ALARM" && e.Service == "web" {
			found = true
		}
	}
	if !found {
		t.Fatalf("alert event missing: %+v", events)
	}
	if _, err := os.Stat(filepath.Join(runs, "alarm-state.json")); err != nil {
		t.Fatal("alarm state must be saved between runs")
	}
}

func TestWatchRefusesBadInputs(t *testing.T) {
	root := watchProject(t, "aws")
	if _, err := runWatch(t, root, "shop", "--once", "--interval", "10ms"); err == nil || !strings.Contains(err.Error(), "--interval") {
		t.Fatalf("tiny interval: %v", err)
	}
	if _, err := runWatch(t, root, "--env", "staging"); err == nil || !strings.Contains(err.Error(), "needs an app") {
		t.Fatalf("--env without app: %v", err)
	}
	if _, err := runWatch(t, watchProject(t, "gcp"), "shop", "--once"); err == nil || !strings.Contains(err.Error(), "CloudWatch") {
		t.Fatalf("gcp deployment: %v", err)
	}
}

// 12 Dec 2026 drill 1b: the operator's IP changed overnight. watch says so when it starts.
func TestWatchWarnsWhenOperatorIPIsNotAllowed(t *testing.T) {
	root := watchProject(t, "aws")
	state, calls := "OK", []string{}
	alarmRunner, triageForAlarm = fakeAlarms(&state, &calls), func(*cobra.Command, *opts, []alerts.Alarm) error { return nil }
	operatorCIDRs = func(*pipeline.P, context.Context) ([]string, string, error) {
		return []string{"198.51.100.23/32"}, "terraform output operator_cidrs", nil
	}
	egressIP = func(context.Context) (string, error) { return "203.0.113.7", nil }
	defer func() {
		alarmRunner, triageForAlarm, operatorCIDRs, egressIP = nil, runTriage, (*pipeline.P).OperatorCIDRs, operator.EgressIP
	}()
	out, err := runWatch(t, root, "shop", "--once")
	if err != nil || !strings.Contains(out, "checks will fail because your IP changed") || !strings.Contains(out, "redeploy or update operator_cidrs") {
		t.Fatalf("%v\n%s", err, out)
	}
	egressIP = func(context.Context) (string, error) { return "198.51.100.23", nil }
	if out, _ = runWatch(t, root, "shop", "--once"); !strings.Contains(out, "operator preflight: this machine's public IP is in operator_cidrs") {
		t.Fatalf("allowed:\n%s", out)
	}
}

// watchEvents reads the watch records (watch.jsonl) of every watch directory, oldest first.
func watchEvents(t *testing.T, root string) []watchEvent {
	t.Helper()
	dirs, _ := filepath.Glob(filepath.Join(root, ".infra-pilot", "runs", "shop", "watch-*"))
	var all []watchEvent
	for _, d := range dirs {
		evs, err := readWatchRecord(filepath.Join(d, watchRecordFile))
		if err != nil {
			t.Fatal(err)
		}
		all = append(all, evs...)
	}
	sort.SliceStable(all, func(i, j int) bool { return all[i].Time.Before(all[j].Time) })
	return all
}

func eventsOf(evs []watchEvent, kind string) []watchEvent {
	var out []watchEvent
	for _, e := range evs {
		if e.Event == kind {
			out = append(out, e)
		}
	}
	return out
}

// Review finding 14 Dec 2026: alarm-back-to-OK is confirmed by infra-pilot itself. When an
// alarm that started a triage returns to OK, watch appends a timestamped "cleared" event to the
// record of the watch that triaged it (also across --once runs from cron).
func TestWatchRecordsAlarmClearedAfterTriage(t *testing.T) {
	root := watchProject(t, "aws")
	state, calls := "OK", []string{}
	alarmRunner, triageForAlarm = fakeAlarms(&state, &calls), func(*cobra.Command, *opts, []alerts.Alarm) error { return nil }
	t0 := time.Date(2026, 12, 14, 10, 0, 0, 0, time.UTC)
	now := t0
	watchNow = func() time.Time { return now }
	defer func() { alarmRunner, triageForAlarm, watchNow = nil, runTriage, time.Now }()

	if _, err := runWatch(t, root, "shop", "--once"); err != nil {
		t.Fatal(err)
	}
	state = "ALARM"
	if _, err := runWatch(t, root, "shop", "--once"); err != nil {
		t.Fatal(err)
	}
	evs := watchEvents(t, root)
	if tr := eventsOf(evs, "triage"); len(tr) != 1 || tr[0].Outcome != "done" || tr[0].Alarms[0] != "shop-web-healthy-hosts" {
		t.Fatalf("triage event: %+v", evs)
	}
	if len(eventsOf(evs, "cleared")) != 0 {
		t.Fatal("not cleared while in ALARM")
	}
	state, now = "OK", t0.Add(7*time.Minute)
	out, err := runWatch(t, root, "shop", "--once")
	if err != nil || !strings.Contains(out, "cleared: shop-web-healthy-hosts is OK") {
		t.Fatalf("%v\n%s", err, out)
	}
	cl := eventsOf(watchEvents(t, root), "cleared")
	if len(cl) != 1 || cl[0].Alarms[0] != "shop-web-healthy-hosts" || cl[0].State != "OK" || !cl[0].Time.Equal(now) || cl[0].Detail == "" {
		t.Fatalf("cleared event: %+v", cl)
	}
	// Recorded once: a later OK poll adds nothing.
	if _, err := runWatch(t, root, "shop", "--once"); err != nil || len(eventsOf(watchEvents(t, root), "cleared")) != 1 {
		t.Fatalf("cleared must be recorded once: %v", err)
	}
}

// --retriage-after (opt-in): an alarm still in ALARM after a declined or escalated triage is
// triaged again once the duration has passed; never without the flag, never before.
func TestWatchRetriageAfterDeclinedOrEscalated(t *testing.T) {
	for name, fail := range map[string]error{
		"declined":  fmt.Errorf("runbook not approved: %w", approval.ErrDeclined),
		"escalated": fmt.Errorf("%w: confidence is low", triage.ErrEscalated),
	} {
		t.Run(name, func(t *testing.T) {
			root := watchProject(t, "aws")
			state, calls := "OK", []string{}
			triaged := 0
			alarmRunner, triageForAlarm = fakeAlarms(&state, &calls), func(_ *cobra.Command, _ *opts, fired []alerts.Alarm) error {
				triaged++
				if len(fired) != 1 || fired[0].State != "ALARM" {
					t.Errorf("fired = %+v", fired)
				}
				return fail
			}
			t0 := time.Date(2026, 12, 14, 10, 0, 0, 0, time.UTC)
			now := t0
			watchNow = func() time.Time { return now }
			defer func() { alarmRunner, triageForAlarm, watchNow = nil, runTriage, time.Now }()

			_, _ = runWatch(t, root, "shop", "--once")
			state = "ALARM"
			_, _ = runWatch(t, root, "shop", "--once")
			if triaged != 1 {
				t.Fatalf("first triage: %d", triaged)
			}
			now = t0.Add(30 * time.Minute)
			if _, _ = runWatch(t, root, "shop", "--once"); triaged != 1 {
				t.Fatal("default off: no re-triage without --retriage-after")
			}
			now = t0.Add(5 * time.Minute)
			if _, _ = runWatch(t, root, "shop", "--once", "--retriage-after", "10m"); triaged != 1 {
				t.Fatal("no re-triage before the duration")
			}
			now = t0.Add(11 * time.Minute)
			out, _ := runWatch(t, root, "shop", "--once", "--retriage-after", "10m")
			if triaged != 2 || !strings.Contains(out, "re-triage: shop-web-healthy-hosts still in ALARM") {
				t.Fatalf("re-triage expected: %d\n%s", triaged, out)
			}
			evs := watchEvents(t, root)
			if rt := eventsOf(evs, "retriage"); len(rt) != 1 || !strings.Contains(rt[0].Detail, name) {
				t.Fatalf("retriage event: %+v", evs)
			}
			if tr := eventsOf(evs, "triage"); len(tr) != 2 || tr[1].Outcome != name {
				t.Fatalf("triage events: %+v", tr)
			}
			// The duration counts from the latest triage.
			now = t0.Add(15 * time.Minute)
			if _, _ = runWatch(t, root, "shop", "--once", "--retriage-after", "10m"); triaged != 2 {
				t.Fatal("re-triage again only after another full duration")
			}
		})
	}
}

// A healed triage is not re-triaged, even when the alarm is still in ALARM (pending clear).
func TestWatchNoRetriageAfterHealedTriage(t *testing.T) {
	root := watchProject(t, "aws")
	state, calls := "OK", []string{}
	triaged := 0
	alarmRunner, triageForAlarm = fakeAlarms(&state, &calls), func(*cobra.Command, *opts, []alerts.Alarm) error { triaged++; return nil }
	now := time.Date(2026, 12, 14, 10, 0, 0, 0, time.UTC)
	watchNow = func() time.Time { return now }
	defer func() { alarmRunner, triageForAlarm, watchNow = nil, runTriage, time.Now }()
	_, _ = runWatch(t, root, "shop", "--once")
	state = "ALARM"
	_, _ = runWatch(t, root, "shop", "--once")
	now = now.Add(time.Hour)
	if _, _ = runWatch(t, root, "shop", "--once", "--retriage-after", "10m"); triaged != 1 {
		t.Fatalf("healed: no re-triage (%d)", triaged)
	}
	if _, err := runWatch(t, root, "shop", "--once", "--retriage-after", "-1m"); err == nil || !strings.Contains(err.Error(), "--retriage-after") {
		t.Fatalf("negative duration: %v", err)
	}
}
