package main

import (
	"bytes"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// project builds a minimal infra-pilot project with one run, without Terraform.
func project(t *testing.T) string {
	t.Helper()
	root := t.TempDir()
	must := func(p, c string) {
		t.Helper()
		if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(p, []byte(c), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	must(filepath.Join(root, "infra-pilot.yaml"), "llm: { provider: claude-code }\n")
	must(filepath.Join(root, "deployments/shop/deploy.yaml"), "apiVersion: infra-pilot/v1\napp: shop\nenvironment: dev\ntarget: { cloud: aws, runtime: serverless-container }\nservices: []\n")
	must(filepath.Join(root, "deployments/shop/terraform/main.tf"), "module \"kms\" {\n  source = \"../../../modules/aws/kms\"\n}\n")
	run := filepath.Join(root, ".infra-pilot/runs/shop/20261203T000000Z")
	must(filepath.Join(run, "run.json"), `{"id":"20261203T000000Z","app":"shop","environment":"dev","kind":"deploy","outcome":"awaiting approval",
	 "gates":{"tools":[{"tool":"checkov","status":"passed"}],"findings":[{"tool":"checkov","id":"CKV_X","title":"thing","accepted_reason":"dev only"}]},
	 "review":{"risk_level":"low","summary":"fine","recommendation":"approve","rationale":"ok","key_changes":[],"concerns":[]}}`)
	must(filepath.Join(run, "plan.json"), `{"resource_changes":[{"address":"module.kms.aws_kms_key.this","module_address":"module.kms","mode":"managed","type":"aws_kms_key","change":{"actions":["create"],"before":null,"after":{"description":"key"},"after_unknown":{},"after_sensitive":{}}}]}`)
	must(filepath.Join(root, ".infra-pilot/runs/shop/latest"), "20261203T000000Z")
	return root
}

func runShow(t *testing.T, root string, args ...string) string {
	t.Helper()
	cmd := rootCmd()
	var out bytes.Buffer
	cmd.SetOut(&out)
	cmd.SetErr(&out)
	cmd.SetArgs(append([]string{"show", "--config", filepath.Join(root, "infra-pilot.yaml"), "--app", "shop"}, args...))
	if err := cmd.Execute(); err != nil {
		t.Fatalf("show %v: %v\n%s", args, err, out.String())
	}
	return out.String()
}

func TestShowSections(t *testing.T) {
	root := project(t)
	cases := map[string]string{
		"summary":  "Plan: 1 create",
		"controls": "accepted: dev only",
		"code":     `module "kms"`,
		"spec":     "apiVersion: infra-pilot/v1",
		"review":   "Recommendation: approve",
		"plan":     "module.kms.aws_kms_key.this",
	}
	for section, want := range cases {
		if out := runShow(t, root, "--section", section); !strings.Contains(out, want) {
			t.Errorf("section %s: want %q in:\n%s", section, want, out)
		}
	}
	if out := runShow(t, root); !strings.Contains(out, "SUMMARY") {
		t.Errorf("default section should be summary:\n%s", out)
	}
}

func TestShowRegenerateWritesReport(t *testing.T) {
	root := project(t)
	out := runShow(t, root, "--regenerate-report")
	html := filepath.Join(root, ".infra-pilot/runs/shop/20261203T000000Z/review.html")
	if _, err := os.Stat(html); err != nil {
		t.Fatalf("review.html not written: %v\n%s", err, out)
	}
}

func TestShowTakesTheAppAsArgument(t *testing.T) {
	root := project(t)
	var opened []string
	old := openReport
	openReport = func(p string) error { opened = append(opened, p); return nil }
	t.Cleanup(func() { openReport = old })
	run := func(args ...string) string {
		t.Helper()
		cmd := rootCmd()
		var out bytes.Buffer
		cmd.SetOut(&out)
		cmd.SetErr(&out)
		cmd.SetArgs(append([]string{"show", "--config", filepath.Join(root, "infra-pilot.yaml")}, args...))
		if err := cmd.Execute(); err != nil {
			t.Fatalf("show %v: %v\n%s", args, err, out.String())
		}
		return out.String()
	}
	if out := run("shop", "--section", "spec"); !strings.Contains(out, "apiVersion: infra-pilot/v1") {
		t.Errorf("show shop:\n%s", out)
	}
	run("shop", "--open")
	if len(opened) != 1 || !strings.HasSuffix(opened[0], filepath.Join("shop", "20261203T000000Z", "review.html")) {
		t.Errorf("show shop --open opened %v", opened)
	}
}
