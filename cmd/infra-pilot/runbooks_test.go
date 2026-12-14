package main

import (
	"bytes"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"infra-pilot/internal/config"
)

func TestRunbooksValidateShippedCatalogue(t *testing.T) {
	var out bytes.Buffer
	if err := validateRunbooks(&out, "../../runbooks", "../../templates/guardrails.yaml", nil); err != nil {
		t.Fatalf("%v\n%s", err, out.String())
	}
	if !strings.Contains(out.String(), "13 ok, 0 failed") {
		t.Fatalf("all 13 runbooks must pass:\n%s", out.String())
	}
}

func TestRunbooksValidateTemplate(t *testing.T) {
	// The commented skeleton in templates/ is a valid runbook once copied under its id.
	raw, err := os.ReadFile("../../templates/runbook.template.yaml")
	if err != nil {
		t.Fatal(err)
	}
	dir := t.TempDir()
	f := filepath.Join(dir, "example-restart-service.yaml")
	if err := os.WriteFile(f, raw, 0o600); err != nil {
		t.Fatal(err)
	}
	var out bytes.Buffer
	if err := validateRunbooks(&out, "../../runbooks", "../../templates/guardrails.yaml", []string{f}); err != nil {
		t.Fatalf("template must validate: %v\n%s", err, out.String())
	}
}

// A file named <x>.template.yaml is a skeleton: exempt from the id == file name rule, still
// fully validated (schema and guardrails).
func TestRunbooksValidateTemplateInPlace(t *testing.T) {
	var out bytes.Buffer
	if err := validateRunbooks(&out, "../../runbooks", "../../templates/guardrails.yaml", []string{"../../templates/runbook.template.yaml"}); err != nil {
		t.Fatalf("templates/runbook.template.yaml must validate in place: %v\n%s", err, out.String())
	}
	if !strings.Contains(out.String(), "1 ok, 0 failed") {
		t.Fatalf("output:\n%s", out.String())
	}
	raw, err := os.ReadFile("../../templates/runbook.template.yaml")
	if err != nil {
		t.Fatal(err)
	}
	dir := t.TempDir()
	// Still validated: a broken template fails.
	broken := filepath.Join(dir, "mine.template.yaml")
	if err := os.WriteFile(broken, []byte(strings.Replace(string(raw), "\nrisk: safe\n", "\nrisk: low\n", 1)), 0o600); err != nil {
		t.Fatal(err)
	}
	out.Reset()
	if err := validateRunbooks(&out, "../../runbooks", "../../templates/guardrails.yaml", []string{broken}); err == nil {
		t.Fatalf("a broken template must fail:\n%s", out.String())
	}
	// The exemption is for *.template.yaml only.
	other := filepath.Join(dir, "other-name.yaml")
	if err := os.WriteFile(other, raw, 0o600); err != nil {
		t.Fatal(err)
	}
	out.Reset()
	if err := validateRunbooks(&out, "../../runbooks", "../../templates/guardrails.yaml", []string{other}); err == nil || !strings.Contains(out.String(), "must match the file name") {
		t.Fatalf("id != file name must still fail: %v\n%s", err, out.String())
	}
}

// Review finding 14 Dec 2026: a copy of the rollback runbook relabelled risk: safe is refused.
func TestRunbooksValidateRefusesRelabelledRisk(t *testing.T) {
	raw, err := os.ReadFile("../../runbooks/ecs-rollback-task-definition.yaml")
	if err != nil {
		t.Fatal(err)
	}
	body := strings.Replace(string(raw), "\nid: ecs-rollback-task-definition\n", "\nid: rollback-relabelled\n", 1)
	body = strings.Replace(body, "\nrisk: approval\n", "\nrisk: safe\n", 1)
	f := filepath.Join(t.TempDir(), "rollback-relabelled.yaml")
	if err := os.WriteFile(f, []byte(body), 0o600); err != nil {
		t.Fatal(err)
	}
	var out bytes.Buffer
	if err := validateRunbooks(&out, "../../runbooks", "../../templates/guardrails.yaml", []string{f}); err == nil ||
		!strings.Contains(out.String(), "min_risk approval") {
		t.Fatalf("relabelled rollback must fail on min_risk: %v\n%s", err, out.String())
	}
}

func TestRunbooksValidateRefusesBadFile(t *testing.T) {
	dir := t.TempDir()
	bad := map[string]string{
		"no-rollback": `id: no-rollback
title: t
description: d
clouds: [aws]
runtimes: [serverless-container]
environments: [dev]
risk: safe
params:
  - {name: service, type: service, required: true, description: s}
steps:
  - action: ecs.force_new_deployment
`,
		"too-wide": `id: too-wide
title: t
description: d
clouds: [aws]
runtimes: [serverless-container]
environments: [dev]
risk: approval
rollback: {runbook: ecs-scale-service, reason: scale back}
params:
  - {name: service, type: service, required: true, description: s}
  - {name: count, type: int, required: true, min: 1, max: 50, description: c}
steps:
  - action: ecs.set_desired_count
    with: {count: $count}
`,
	}
	for id, body := range bad {
		f := filepath.Join(dir, id+".yaml")
		if err := os.WriteFile(f, []byte(body), 0o600); err != nil {
			t.Fatal(err)
		}
		var out bytes.Buffer
		if err := validateRunbooks(&out, "../../runbooks", "../../templates/guardrails.yaml", []string{f}); err == nil {
			t.Errorf("%s must fail:\n%s", id, out.String())
		}
	}
}

func TestRunbooksPreviewPrintsCommandsOnly(t *testing.T) {
	c := testConfigAt(t, "../..")
	cat, g, err := loadGuarded(c)
	if err != nil {
		t.Fatal(err)
	}
	var out bytes.Buffer
	if err := previewRunbook(&out, c, cat, g, "ecs-scale-service", "", "api", map[string]string{"count": "2"}, false); err != nil {
		t.Fatal(err)
	}
	for _, want := range []string{"DRY RUN ecs-scale-service", "nothing is executed", "--desired-count 2", "Rollback  ecs-scale-service"} {
		if !strings.Contains(out.String(), want) {
			t.Errorf("preview lacks %q:\n%s", want, out.String())
		}
	}
	if err := previewRunbook(&out, c, cat, g, "ecs-scale-service", "", "api", map[string]string{"count": "9"}, false); err == nil {
		t.Error("a value outside the limits must be refused in a preview")
	}
}

func testConfigAt(t *testing.T, root string) *config.Config {
	t.Helper()
	c, err := config.Load(filepath.Join(root, config.FileName))
	if err != nil {
		t.Fatal(err)
	}
	return c
}
