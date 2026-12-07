package main

import (
	"bytes"
	"context"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/spf13/cobra"

	"infra-pilot/internal/execx"
	"infra-pilot/internal/trace"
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
	alarmRunner, triageForAlarm = fakeAlarms(&state, &calls), func(_ *cobra.Command, o *opts) error {
		triaged++
		if o.app != "shop" {
			t.Errorf("triage of %q", o.app)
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
