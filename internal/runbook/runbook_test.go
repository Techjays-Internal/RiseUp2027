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
		"k8s-rollback-deployment", "k8s-rollout-restart", "k8s-scale-deployment", "lambda-raise-memory", "lambda-raise-timeout",
		"llm-restart-model", "llm-scale-gateway", "llm-switch-to-hosted", "llm-switch-to-local"}
	var got []string
	for _, r := range c.Runbooks {
		got = append(got, r.ID)
	}
	if strings.Join(got, ",") != strings.Join(want, ",") {
		t.Fatalf("catalogue = %v, want %v", got, want)
	}
	// Only restarts are safe; anything that changes capacity, versions or limits needs a human.
	for _, r := range c.Runbooks {
		safe := r.ID == "ecs-restart-service" || r.ID == "k8s-rollout-restart" || r.ID == "llm-restart-model"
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
		{"pattern on an int", "min: 1, max: 4, ", "min: 1, max: 4, pattern: x, ", "pattern only applies"},
		{"bad service pattern", "{name: service, type: service, required: true,", "{name: service, type: service, required: true, pattern: \"(\",", "pattern"},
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

const envRB = `id: demo
title: Demo
description: Demo runbook.
clouds: [aws]
runtimes: [serverless-container]
environments: [dev]
risk: approval
params:
  - {name: service, type: service, required: true, description: svc}
  - {name: variable, type: enum, required: true, allowed: [LLM_PRIMARY_ROUTE], description: v}
steps:
  - action: ecs.set_env
    with: {name: $variable, value: hosted}
`

// Enum action arguments: a runbook may narrow the action's allowlist, never widen it.
func TestParseEnumArguments(t *testing.T) {
	cases := []struct{ name, from, to, want string }{
		{"valid", "", "", ""},
		{"variable outside the action allowlist", "allowed: [LLM_PRIMARY_ROUTE]", "allowed: [LLM_PRIMARY_ROUTE, PATH]", "does not accept"},
		{"literal value outside the enum", "value: hosted", "value: anything", "is not one of local, hosted"},
		{"literal name outside the allowlist", "name: $variable, value: hosted", "name: AWS_SECRET_ACCESS_KEY, value: hosted", "is not one of"},
		{"enum argument from a string param", "type: enum, required: true, allowed: [LLM_PRIMARY_ROUTE]", "type: string, required: true, pattern: \"[A-Z_]+\"", "needs an enum param"},
		{"optional enum param", "type: enum, required: true", "type: enum, required: false", "optional param"},
	}
	for _, c := range cases {
		src := strings.Replace(envRB, c.from, c.to, 1)
		if c.from != "" && src == envRB {
			t.Fatalf("%s: fixture does not contain %q", c.name, c.from)
		}
		_, err := Parse([]byte(src))
		if (c.want == "") != (err == nil) || (err != nil && !strings.Contains(err.Error(), c.want)) {
			t.Errorf("%s: err = %v, want %q", c.name, err, c.want)
		}
	}
}

var llmApp = App{Name: "chat", Cloud: "aws", Environment: "dev",
	Services: map[string]string{"model": "serverless-container", "gateway": "serverless-container", "api": "serverless-container"}}

func TestLLMRunbookPolicy(t *testing.T) {
	c := catalogue(t)
	cases := []struct {
		name string
		p    Proposal
		want string
	}{
		{"restart model", Proposal{"llm-restart-model", map[string]string{"service": "model"}}, ""},
		{"restart the gateway with the model runbook", Proposal{"llm-restart-model", map[string]string{"service": "gateway"}}, "acts only on services whose name matches"},
		{"restart an app service with the model runbook", Proposal{"llm-restart-model", map[string]string{"service": "api"}}, "\"api\" does not"},
		{"scale gateway max", Proposal{"llm-scale-gateway", map[string]string{"service": "gateway", "count": "4"}}, ""},
		{"scale gateway min", Proposal{"llm-scale-gateway", map[string]string{"service": "gateway", "count": "1"}}, ""},
		{"scale gateway above max", Proposal{"llm-scale-gateway", map[string]string{"service": "gateway", "count": "5"}}, "outside its limits 1..4"},
		{"scale gateway to zero", Proposal{"llm-scale-gateway", map[string]string{"service": "gateway", "count": "0"}}, "outside its limits 1..4"},
		{"scale the model with the gateway runbook", Proposal{"llm-scale-gateway", map[string]string{"service": "model", "count": "2"}}, "\"model\" does not"},
		{"switch to hosted", Proposal{"llm-switch-to-hosted", map[string]string{"service": "gateway", "variable": "LLM_PRIMARY_ROUTE"}}, ""},
		{"switch fallback to local", Proposal{"llm-switch-to-local", map[string]string{"service": "gateway", "variable": "LLM_FALLBACK_ROUTE"}}, ""},
		{"switch an arbitrary variable", Proposal{"llm-switch-to-hosted", map[string]string{"service": "gateway", "variable": "PATH"}}, "is not one of LLM_PRIMARY_ROUTE, LLM_FALLBACK_ROUTE"},
		{"switch without variable", Proposal{"llm-switch-to-hosted", map[string]string{"service": "gateway"}}, "needs parameter \"variable\""},
		{"value is not a parameter", Proposal{"llm-switch-to-hosted", map[string]string{"service": "gateway", "variable": "LLM_PRIMARY_ROUTE", "value": "evil"}}, "no parameter \"value\""},
		{"switch the model service", Proposal{"llm-switch-to-hosted", map[string]string{"service": "model", "variable": "LLM_PRIMARY_ROUTE"}}, "\"model\" does not"},
	}
	for _, tc := range cases {
		res, err := c.Check(llmApp, tc.p)
		if tc.want == "" {
			if err != nil || res == nil {
				t.Errorf("%s: expected executable, got %v", tc.name, err)
			}
			continue
		}
		var pe *PolicyError
		if !errors.As(err, &pe) || !strings.Contains(err.Error(), tc.want) {
			t.Errorf("%s: err = %v, want policy rejection containing %q", tc.name, err, tc.want)
		}
	}
	ids := func(rs []*Runbook) string {
		var out []string
		for _, r := range rs {
			out = append(out, r.ID)
		}
		return strings.Join(out, ",")
	}
	if got := ids(c.Eligible(llmApp)); got != "ecs-raise-memory,ecs-restart-service,ecs-rollback-task-definition,ecs-scale-service,llm-restart-model,llm-scale-gateway,llm-switch-to-hosted,llm-switch-to-local" {
		t.Errorf("LLM app: %s", got)
	}
	// The AI is offered only the matching services for each LLM runbook.
	if got := strings.Join(c.Get("llm-restart-model").Services(llmApp), ","); got != "model" {
		t.Errorf("model runbook services = %s", got)
	}
	if got := strings.Join(c.Get("llm-switch-to-hosted").Services(llmApp), ","); got != "gateway" {
		t.Errorf("gateway runbook services = %s", got)
	}
	// Patterns are the Go conventions used by the fault scenarios too.
	for id, want := range map[string]string{"llm-restart-model": ModelServicePattern, "llm-scale-gateway": GatewayServicePattern,
		"llm-switch-to-hosted": GatewayServicePattern, "llm-switch-to-local": GatewayServicePattern} {
		if got := c.Get(id).Param("service").Pattern; got != want {
			t.Errorf("%s service pattern = %q, want %q", id, got, want)
		}
	}
	if p := c.Get("llm-scale-gateway").Param("count"); *p.Min != 1 || *p.Max != 4 {
		t.Errorf("llm-scale-gateway count limits = %d..%d", *p.Min, *p.Max)
	}
	// Patterns are anchored: "api-gateway-model" is neither.
	for _, n := range []string{"api-gateway", "modeler", "my-model", "gateway2"} {
		if fullMatch(ModelServicePattern, n) || fullMatch(GatewayServicePattern, n) {
			t.Errorf("%s must not match the LLM service patterns", n)
		}
	}
}
