package main

import (
	"bytes"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"infra-pilot/internal/alerts"
	"infra-pilot/internal/approval"
	"infra-pilot/internal/build"
	"infra-pilot/internal/pipeline"
)

func runCLI(t *testing.T, root string, args ...string) (string, error) {
	t.Helper()
	cmd := rootCmd()
	var out bytes.Buffer
	cmd.SetOut(&out)
	cmd.SetErr(&out)
	cmd.SetArgs(append(args[:1:1], append([]string{"--config", filepath.Join(root, "infra-pilot.yaml")}, args[1:]...)...))
	err := cmd.Execute()
	return out.String(), err
}

func TestRunbooksCommandListsCatalogue(t *testing.T) {
	root := project(t)
	abs, _ := filepath.Abs(filepath.Join("..", "..", "runbooks"))
	cfg := "llm: { provider: claude-code }\nrunbooks: { dir: " + abs + " }\n"
	if err := os.WriteFile(filepath.Join(root, "infra-pilot.yaml"), []byte(cfg), 0o644); err != nil {
		t.Fatal(err)
	}
	out, err := runCLI(t, root, "runbooks")
	if err != nil {
		t.Fatalf("%v\n%s", err, out)
	}
	for _, want := range []string{"ecs-scale-service", "serverless-container", "count (int 1..4)", "k8s-rollout-restart", "safe",
		"lambda-raise-timeout", "13 runbook(s)", "llm-switch-to-hosted", "variable (one of LLM_PRIMARY_ROUTE|LLM_FALLBACK_ROUTE)", "auto-approval of safe runbooks in dev: off"} {
		if !strings.Contains(out, want) {
			t.Errorf("runbooks output missing %q:\n%s", want, out)
		}
	}
}

func TestFaultRefusesNonDevBeforeTouchingAnything(t *testing.T) {
	root := project(t)
	staging := "apiVersion: infra-pilot/v1\napp: shop\nenvironment: staging\ntarget: { cloud: aws, runtime: serverless-container }\nservices:\n  - { name: api, image: nginx, port: 80, cpu: 256, memory: 512, replicas: 1 }\n"
	if err := os.WriteFile(filepath.Join(root, "deployments/shop/deploy.yaml"), []byte(staging), 0o644); err != nil {
		t.Fatal(err)
	}
	out, err := runCLI(t, root, "fault", "shop", "--scenario", "ecs-scale-zero")
	if err == nil || !strings.Contains(err.Error(), "only runs in the dev environment") {
		t.Fatalf("err = %v\n%s", err, out)
	}
	if _, err := runCLI(t, root, "fault", "shop", "--scenario", "drop-database"); err == nil || !strings.Contains(err.Error(), "unknown scenario") {
		t.Fatalf("unknown scenario: %v", err)
	}
}

func TestTriageAlarmFlagReadsTheAlarmReadOnly(t *testing.T) {
	root := watchProject(t, "aws")
	state, calls := "ALARM", []string{}
	alarmRunner = fakeAlarms(&state, &calls)
	defer func() { alarmRunner = nil }()
	_, err := runCLI(t, root, "triage", "shop", "--alarm", "shop-web-p95")
	if err == nil || !strings.Contains(err.Error(), `alarm "shop-web-p95" is not an alarm of shop`) || !strings.Contains(err.Error(), "shop-web-healthy-hosts") {
		t.Fatalf("unknown alarm: %v", err)
	}
	for _, c := range calls {
		if c != "cloudwatch describe-alarms" && c != "cloudwatch list-tags-for-resource" {
			t.Fatalf("non read-only call %q", c)
		}
	}
	gcp := watchProject(t, "gcp")
	if _, err := runCLI(t, gcp, "triage", "shop", "--alarm", "x"); err == nil || !strings.Contains(err.Error(), "reads CloudWatch alarms") {
		t.Fatalf("gcp: %v", err)
	}
}

func TestAlarmAndDeployRecordConversion(t *testing.T) {
	th := 8.0
	at := time.Date(2026, 12, 6, 9, 15, 0, 0, time.UTC)
	got := toAlerts([]alerts.Alarm{{Name: "a", State: "ALARM", Service: "gateway", Metric: "TargetResponseTime", Namespace: "AWS/ApplicationELB",
		Statistic: "p95", Threshold: &th, Comparison: "GreaterThanThreshold", Period: 60, EvaluationPeriods: 3, Reason: "r", Description: "d", Since: at,
		Dimensions: []alerts.Dimension{{Name: "TargetGroup", Value: "tg"}}}})
	if len(got) != 1 || got[0].Condition() != "p95 TargetResponseTime > 8 for 3 × 60 s" || got[0].Dimensions[0].Value != "tg" ||
		got[0].Description != "d" || got[0].Reason != "r" || !got[0].Since.Equal(at) || !got[0].Firing() {
		t.Fatalf("toAlerts = %+v", got)
	}
	if deployRecord(nil) != nil {
		t.Fatal("no run, no record")
	}
	r := &pipeline.Run{ID: "20261205T171000Z", Outcome: "deployed", Approval: &approval.Record{Approver: "engineer", ApprovedAt: at},
		PR: &pipeline.PRRecord{HeadSHA: "0123456789abcdef0123"}, Images: []build.Image{{Service: "api", Ref: "repo/api:1", Digest: "sha256:aa"}}}
	d := deployRecord(r)
	if d.GitSHA != "0123456789abcdef0123" || d.RunID != r.ID || len(d.Images) != 1 || d.Images[0].Digest != "sha256:aa" || !d.At.Equal(at) {
		t.Fatalf("deployRecord = %+v", d)
	}
}
