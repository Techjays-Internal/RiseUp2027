package main

import (
	"bytes"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"infra-pilot/internal/runbook"
	"infra-pilot/internal/spec"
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

func TestFaultService(t *testing.T) {
	s := &spec.Spec{App: "shop", Environment: "dev", Target: spec.Target{Cloud: "aws", Runtime: "serverless-container"},
		Services: []spec.Service{{Name: "api"}, {Name: "web"}, {Name: "fn", Runtime: "function"}}}
	ecs := runbook.GetScenario("ecs-scale-zero")
	if _, err := faultService(s, ecs, ""); err == nil || !strings.Contains(err.Error(), "--service") {
		t.Errorf("several candidates need --service: %v", err)
	}
	if got, err := faultService(s, ecs, "web"); err != nil || got != "web" {
		t.Errorf("explicit service: %q %v", got, err)
	}
	if _, err := faultService(s, ecs, "fn"); err == nil {
		t.Error("a function is not an ECS service")
	}
	if _, err := faultService(s, runbook.GetScenario("k8s-scale-zero"), ""); err == nil {
		t.Error("no kubernetes service")
	}
	s.Services = s.Services[:1]
	if got, err := faultService(s, ecs, ""); err != nil || got != "api" {
		t.Errorf("single candidate: %q %v", got, err)
	}
	s.Environment = "prod"
	if _, err := faultService(s, ecs, "api"); err == nil {
		t.Error("prod must be refused")
	}
}
