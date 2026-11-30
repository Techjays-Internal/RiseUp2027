package runbook

import (
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// The shipped catalogue must always load: a broken runbook file would otherwise only show up
// during an incident.
func TestShippedCatalogueLoads(t *testing.T) {
	c, err := Load(filepath.Join("..", "..", "runbooks"))
	if err != nil {
		t.Fatalf("runbooks/ does not load: %v", err)
	}
	want := []string{"ecs-raise-memory", "ecs-restart-service", "ecs-rollback-task-definition", "ecs-scale-service",
		"k8s-rollback-deployment", "k8s-rollout-restart", "k8s-scale-deployment", "lambda-raise-memory", "lambda-raise-timeout"}
	var got []string
	for _, r := range c.Runbooks {
		got = append(got, r.ID)
	}
	if strings.Join(got, ",") != strings.Join(want, ",") {
		t.Fatalf("catalogue = %v, want %v", got, want)
	}
	// Only restarts are safe; anything that changes capacity, versions or limits needs a human.
	for _, r := range c.Runbooks {
		safe := r.ID == "ecs-restart-service" || r.ID == "k8s-rollout-restart"
		if (r.Risk == RiskSafe) != safe {
			t.Errorf("%s: risk %s", r.ID, r.Risk)
		}
	}
	if p := c.Get("ecs-scale-service").Param("count"); *p.Min != 1 || *p.Max != 4 {
		t.Errorf("ecs-scale-service count limits = %d..%d, want 1..4", *p.Min, *p.Max)
	}
	if p := c.Get("ecs-raise-memory").Param("memory_mib"); *p.Max != 4096 {
		t.Errorf("ecs-raise-memory cap = %d, want 4096", *p.Max)
	}
}

const validRB = `id: demo
title: Demo
description: Demo runbook.
clouds: [aws]
runtimes: [serverless-container]
environments: [dev]
risk: approval
params:
  - {name: service, type: service, required: true, description: svc}
  - {name: count, type: int, required: true, min: 1, max: 4, description: n}
steps:
  - action: ecs.set_desired_count
    with: {count: $count}
`

func TestParseValidation(t *testing.T) {
	cases := []struct {
		name, from, to, want string
	}{
		{"valid", "", "", ""},
		{"unknown field (typo removes a limit)", "max: 4", "maximum: 4", "field maximum not found"},
		{"unbounded int", "min: 1, max: 4, ", "", "int needs min and max"},
		{"unknown action", "ecs.set_desired_count", "shell.run", "unknown action"},
		{"action of another runtime", "ecs.set_desired_count\n    with: {count: $count}", "k8s.scale\n    with: {replicas: $count}", "is for runtime kubernetes"},
		{"missing argument", "with: {count: $count}", "with: {}", "needs argument"},
		{"unknown param reference", "$count", "$counts", "unknown param"},
		{"literal not an int", "$count", "two", "must be an integer"},
		{"bad risk", "risk: approval", "risk: low", "risk \"low\""},
		{"bad runtime", "runtimes: [serverless-container]", "runtimes: [vm]", "runtime \"vm\""},
		{"no environments", "environments: [dev]", "environments: []", "environments is required"},
		{"no service param", "{name: service, type: service, required: true, description: svc}", "{name: target, type: enum, allowed: [a], description: svc}", "exactly one parameter of type service"},
		{"bad id", "id: demo", "id: Demo_1", "kebab-case"},
		{"unused param", "  - {name: count", "  - {name: spare, type: enum, allowed: [a], description: x}\n  - {name: count", "not used"},
	}
	for _, c := range cases {
		src := validRB
		if c.from != "" {
			if !strings.Contains(src, c.from) {
				t.Fatalf("%s: fixture does not contain %q", c.name, c.from)
			}
			src = strings.Replace(src, c.from, c.to, 1)
		}
		_, err := Parse([]byte(src))
		switch {
		case c.want == "" && err != nil:
			t.Errorf("%s: unexpected error %v", c.name, err)
		case c.want != "" && (err == nil || !strings.Contains(err.Error(), c.want)):
			t.Errorf("%s: err = %v, want %q", c.name, err, c.want)
		}
	}
}

func TestLoadRejectsMismatchedFileNameAndEmptyDir(t *testing.T) {
	dir := t.TempDir()
	if _, err := Load(dir); err == nil {
		t.Fatal("an empty catalogue must be an error")
	}
	if err := os.WriteFile(filepath.Join(dir, "other.yaml"), []byte(validRB), 0o644); err != nil {
		t.Fatal(err)
	}
	if _, err := Load(dir); err == nil || !strings.Contains(err.Error(), "must match the file name") {
		t.Fatalf("err = %v", err)
	}
	os.Remove(filepath.Join(dir, "other.yaml"))
	os.WriteFile(filepath.Join(dir, "demo.yaml"), []byte(validRB), 0o644)
	c, err := Load(dir)
	if err != nil || len(c.Runbooks) != 1 || c.Get("demo") == nil {
		t.Fatalf("load: %v %+v", err, c)
	}
}

func catalogue(t *testing.T) *Catalogue {
	t.Helper()
	c, err := Load(filepath.Join("..", "..", "runbooks"))
	if err != nil {
		t.Fatal(err)
	}
	return c
}

var ecsApp = App{Name: "shop", Cloud: "aws", Environment: "dev",
	Services: map[string]string{"api": "serverless-container", "web": "serverless-container", "fn": "function"}}

func TestPolicyCheck(t *testing.T) {
	c := catalogue(t)
	prod := ecsApp
	prod.Environment = "qa"
	gcp := ecsApp
	gcp.Cloud = "gcp"
	cases := []struct {
		name string
		app  App
		p    Proposal
		want string // "" = executable
	}{
		{"restart", ecsApp, Proposal{"ecs-restart-service", map[string]string{"service": "api"}}, ""},
		{"scale within limits", ecsApp, Proposal{"ecs-scale-service", map[string]string{"service": "api", "count": "4"}}, ""},
		{"scale above max", ecsApp, Proposal{"ecs-scale-service", map[string]string{"service": "api", "count": "5"}}, "outside its limits 1..4"},
		{"scale to zero", ecsApp, Proposal{"ecs-scale-service", map[string]string{"service": "api", "count": "0"}}, "outside its limits"},
		{"not an integer", ecsApp, Proposal{"ecs-scale-service", map[string]string{"service": "api", "count": "two"}}, "must be an integer"},
		{"missing required", ecsApp, Proposal{"ecs-scale-service", map[string]string{"service": "api"}}, "needs parameter \"count\""},
		{"unknown param", ecsApp, Proposal{"ecs-restart-service", map[string]string{"service": "api", "force": "true"}}, "no parameter \"force\""},
		{"unknown runbook", ecsApp, Proposal{"delete-everything", nil}, "not in the catalogue"},
		{"unknown service", ecsApp, Proposal{"ecs-restart-service", map[string]string{"service": "db"}}, "not a service of shop"},
		{"wrong runtime", ecsApp, Proposal{"ecs-restart-service", map[string]string{"service": "fn"}}, "fn runs on function"},
		{"k8s runbook on ECS", ecsApp, Proposal{"k8s-rollout-restart", map[string]string{"service": "api"}}, "api runs on serverless-container"},
		{"environment not allowed", prod, Proposal{"ecs-restart-service", map[string]string{"service": "api"}}, "not allowed in environment \"qa\""},
		{"wrong cloud", gcp, Proposal{"ecs-restart-service", map[string]string{"service": "api"}}, "supports aws, not gcp"},
		{"memory above cap", ecsApp, Proposal{"ecs-raise-memory", map[string]string{"service": "api", "memory_mib": "8192"}}, "outside its limits 512..4096"},
		{"lambda timeout", ecsApp, Proposal{"lambda-raise-timeout", map[string]string{"service": "fn", "timeout_seconds": "30"}}, ""},
		{"lambda timeout above cap", ecsApp, Proposal{"lambda-raise-timeout", map[string]string{"service": "fn", "timeout_seconds": "900"}}, "outside its limits 3..300"},
	}
	for _, tc := range cases {
		res, err := c.Check(tc.app, tc.p)
		if tc.want == "" {
			if err != nil || res == nil || res.Service == "" {
				t.Errorf("%s: expected executable, got %v", tc.name, err)
			}
			continue
		}
		var pe *PolicyError
		if !errors.As(err, &pe) || !strings.Contains(err.Error(), tc.want) || res != nil {
			t.Errorf("%s: err = %v, want policy rejection containing %q", tc.name, err, tc.want)
		}
	}
}

func TestResolvedValues(t *testing.T) {
	res, err := catalogue(t).Check(ecsApp, Proposal{"ecs-scale-service", map[string]string{"service": "web", "count": " 3 "}})
	if err != nil {
		t.Fatal(err)
	}
	if res.Service != "web" || res.Runtime != "serverless-container" || res.Ints["count"] != 3 {
		t.Fatalf("resolved = %+v", res)
	}
	if got := res.ParamsText(); got != "service=web count=3" {
		t.Fatalf("ParamsText = %q", got)
	}
	if got := res.intArg(res.Runbook.Steps[0], "count"); got != 3 {
		t.Fatalf("step argument = %d", got)
	}
}

func TestEligible(t *testing.T) {
	c := catalogue(t)
	ids := func(rs []*Runbook) string {
		var out []string
		for _, r := range rs {
			out = append(out, r.ID)
		}
		return strings.Join(out, ",")
	}
	if got := ids(c.Eligible(ecsApp)); got != "ecs-raise-memory,ecs-restart-service,ecs-rollback-task-definition,ecs-scale-service,lambda-raise-memory,lambda-raise-timeout" {
		t.Errorf("ECS+function app: %s", got)
	}
	k8s := App{Name: "v", Cloud: "aws", Environment: "dev", Services: map[string]string{"vote": "kubernetes"}}
	if got := ids(c.Eligible(k8s)); got != "k8s-rollback-deployment,k8s-rollout-restart,k8s-scale-deployment" {
		t.Errorf("k8s app: %s", got)
	}
	vm := App{Name: "v", Cloud: "aws", Environment: "dev", Services: map[string]string{"box": "vm"}}
	if got := c.Eligible(vm); len(got) != 0 {
		t.Errorf("VM app has no runbooks, got %s", ids(got))
	}
}
