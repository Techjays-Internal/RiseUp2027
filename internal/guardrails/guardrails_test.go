package guardrails

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"reflect"
	"runtime"
	"strings"
	"testing"
	"time"

	"infra-pilot/internal/remediate"
	"infra-pilot/internal/runbook"
)

func root(t *testing.T) string {
	_, file, _, _ := runtime.Caller(0)
	return filepath.Join(filepath.Dir(file), "..", "..")
}

func shipped(t *testing.T) *Guardrails {
	t.Helper()
	g, err := Load(filepath.Join(root(t), "templates", "guardrails.yaml"))
	if err != nil {
		t.Fatal(err)
	}
	return g
}

// The YAML is the source of truth and equals Default(), whose values equal the limits the code
// and catalogue enforced before (no regression).
func TestShippedFileEqualsDefault(t *testing.T) {
	g := shipped(t)
	if !reflect.DeepEqual(*g, Default()) {
		t.Fatalf("templates/guardrails.yaml differs from Default():\n%+v\n%+v", *g, Default())
	}
	d := Default()
	if !reflect.DeepEqual(d.Actions["ecs.set_env"].Enums["name"], runbook.RouteEnvNames) ||
		!reflect.DeepEqual(d.Actions["ecs.set_env"].Enums["value"], runbook.RouteEnvValues) {
		t.Fatal("ecs.set_env allowlist must equal runbook.RouteEnvNames / RouteEnvValues")
	}
	if len(d.Actions) != len(runbook.ActionNames()) {
		t.Fatalf("default allowlist must cover every built-in action: %d vs %d", len(d.Actions), len(runbook.ActionNames()))
	}
}

func TestMissingFileGivesDefault(t *testing.T) {
	g, err := Load(filepath.Join(t.TempDir(), "absent.yaml"))
	if err != nil || !reflect.DeepEqual(*g, Default()) {
		t.Fatalf("missing file: %v", err)
	}
}

// Every shipped runbook passes the guardrails, including the rollback requirement.
func TestAllShippedRunbooksPass(t *testing.T) {
	cat, err := runbook.Load(filepath.Join(root(t), "runbooks"))
	if err != nil {
		t.Fatal(err)
	}
	if len(cat.Runbooks) != 13 {
		t.Fatalf("expected 13 runbooks, got %d", len(cat.Runbooks))
	}
	if err := shipped(t).ValidateCatalogue(cat); err != nil {
		t.Fatal(err)
	}
	for _, r := range cat.Runbooks {
		if r.Rollback == nil {
			t.Errorf("%s has no rollback", r.ID)
		}
	}
}

func TestFileCannotWiden(t *testing.T) {
	for name, y := range map[string]string{
		"unknown action":     "actions: {ecs.delete_service: {}}",
		"unknown enum value": "actions: {ecs.set_env: {enums: {name: [AWS_SECRET], value: [local]}}}",
		"missing bounds":     "actions: {k8s.scale: {}}",
		"bounds on non-int":  "actions: {k8s.rollout_undo: {bounds: {x: {min: 1, max: 2}}}}",
		"unknown field":      "actions: {k8s.rollout_undo: {}}\nmax_everything: 1",
		"no hard stop":       "actions: {k8s.rollout_undo: {}}\nhard_stop: {on_failed_step: false}",
		"approval tier auto": "actions: {k8s.rollout_undo: {}}\nrisk_tiers: {safe: safe, approval: safe}",
		"two incidents runs": "actions: {k8s.rollout_undo: {}}\nlimits: {max_executions_per_incident: 2}",
		"wider blast radius": "actions: {k8s.rollout_undo: {}}\nblast_radius: {services_per_execution: 3, max_steps_per_runbook: 4, scope: incident-app}",
		"other scope":        "actions: {k8s.rollout_undo: {}}\nblast_radius: {services_per_execution: 1, max_steps_per_runbook: 4, scope: any-app}",
	} {
		if _, err := Parse([]byte("version: 1\n" + y)); err == nil {
			t.Errorf("%s: accepted", name)
		}
	}

	// Review finding 16 Dec 2026: a copy of the shipped file could widen the built-in limits
	// (count max 40, 100 runs per hour, no cooldown) and still pass `runbooks validate`.
	// Default() is the ceiling: each case changes ONE field of the shipped file; a widening is
	// refused with an error naming the field, the file value and the built-in limit; a narrowing
	// loads.
	raw, err := os.ReadFile(filepath.Join(root(t), "templates", "guardrails.yaml"))
	if err != nil {
		t.Fatal(err)
	}
	shippedYAML := string(raw)
	if _, err := Parse(raw); err != nil {
		t.Fatalf("shipped file: %v", err)
	}
	cases := []struct {
		name, old, new string
		want           string // "" = a narrowing: must load
	}{
		// Widening: refused.
		{"int bound max raised", "count: {min: 1, max: 4}", "count: {min: 1, max: 40}", "actions.ecs.set_desired_count.bounds.count.max: 40 exceeds the built-in limit 4"},
		{"int bound min lowered", "replicas: {min: 1, max: 4}", "replicas: {min: 0, max: 4}", "actions.k8s.scale.bounds.replicas.min: 0 is below the built-in limit 1"},
		{"lambda memory raised", "memory_mb: {min: 128, max: 3008}", "memory_mb: {min: 128, max: 10240}", "actions.lambda.raise_memory.bounds.memory_mb.max"},
		{"wait timeout raised", "timeout_seconds: {min: 3, max: 300}", "timeout_seconds: {min: 3, max: 900}", "actions.lambda.raise_timeout.bounds.timeout_seconds.max"},
		{"enum value added", "value: [local, hosted]", "value: [local, hosted, debug]", "actions.ecs.set_env.enums.value: \"debug\""},
		{"min_risk lowered", "min_risk: approval        # capacity\n    bounds:\n      count", "min_risk: safe            # capacity\n    bounds:\n      count", "actions.ecs.set_desired_count.min_risk: safe is below the built-in limit approval"},
		{"action added", "actions:\n", "actions:\n  ecs.delete_service:\n    min_risk: approval\n", "actions.ecs.delete_service: not on the built-in allowlist"},
		{"forbidden entry removed", "shell, exec]", "shell]", "forbidden_actions: built-in entry \"exec\" is missing"},
		{"more steps", "max_steps_per_runbook: 4", "max_steps_per_runbook: 10", "blast_radius.max_steps_per_runbook: 10 exceeds the built-in limit 4"},
		{"two runs per incident", "max_executions_per_incident: 1", "max_executions_per_incident: 2", "limits.max_executions_per_incident: 2"},
		{"higher hourly limit", "max_executions_per_app_per_hour: 3", "max_executions_per_app_per_hour: 100", "limits.max_executions_per_app_per_hour: 100 is outside 1..3"},
		{"hourly limit off (0)", "max_executions_per_app_per_hour: 3", "max_executions_per_app_per_hour: 0", "limits.max_executions_per_app_per_hour: 0 is outside 1..3"},
		{"no cooldown", "cooldown_minutes: 10", "cooldown_minutes: 0", "limits.cooldown_minutes: 0 is shorter than the built-in limit 10"},
		{"shorter cooldown", "cooldown_minutes: 10", "cooldown_minutes: 5", "limits.cooldown_minutes: 5 is shorter than the built-in limit 10"},
		{"environment added", "allowed: [dev, staging, prod]", "allowed: [dev, staging, prod, perf]", "environments.allowed: \"perf\""},
		{"approval risk to safe tier", "approval: approval  #", "approval: safe  #", "risk_tiers.approval: safe is more permissive than the built-in limit approval"},
		{"unknown risk tier key", "risk_tiers:\n", "risk_tiers:\n  high: safe\n", "risk_tiers.high: not a runbook risk"},
		{"rollback not required", "require_rollback: true", "require_rollback: false", "require_rollback: false drops the built-in limit true"},
		{"no hard stop on failed step", "on_failed_step: true", "on_failed_step: false", "hard_stop.on_failed_step"},
		{"no hard stop on failed re-verify", "on_failed_reverify: true", "on_failed_reverify: false", "hard_stop.on_failed_step and hard_stop.on_failed_reverify"},
		{"shorter human-only window", "human_only_hours: 24", "human_only_hours: 1", "hard_stop.human_only_hours: 1 is shorter than the built-in limit 24"},
		{"read-only tool added", "kubectl_read]", "kubectl_read, shell_exec]", "read_only_tools: \"shell_exec\""},
		{"redaction sample removed", "    - rule: bare KEY name\n      input: MASTER_KEY=example-key-value\n      secret: example-key-value\n", "", "redaction.samples: built-in sample \"bare KEY name\""},
		{"redaction sample changed", "secret: example-key-value", "secret: example", "redaction.samples: built-in sample \"bare KEY name\""},
		// Narrowing: allowed.
		{"int bound narrowed", "count: {min: 1, max: 4}", "count: {min: 1, max: 2}", ""},
		{"int bound min raised", "memory_mib: {min: 512, max: 4096}", "memory_mib: {min: 1024, max: 2048}", ""},
		{"enum value removed", "value: [local, hosted]", "value: [local]", ""},
		{"min_risk raised", "min_risk: safe            # restart: same task definition", "min_risk: approval", ""},
		{"action removed", "  k8s.rollout_undo:\n    min_risk: approval        # running revision\n", "", ""},
		{"forbidden entry added", "shell, exec]", "shell, exec, purge]", ""},
		{"fewer steps", "max_steps_per_runbook: 4", "max_steps_per_runbook: 2", ""},
		{"propose only", "max_executions_per_incident: 1", "max_executions_per_incident: 0", ""},
		{"lower hourly limit", "max_executions_per_app_per_hour: 3", "max_executions_per_app_per_hour: 1", ""},
		{"longer cooldown", "cooldown_minutes: 10", "cooldown_minutes: 30", ""},
		{"environment removed", "allowed: [dev, staging, prod]", "allowed: [dev]", ""},
		{"safe risk needs approval", "safe: safe          #", "safe: approval      #", ""},
		{"approval risk forbidden", "approval: approval  #", "approval: forbidden  #", ""},
		{"longer human-only window", "human_only_hours: 24", "human_only_hours: 48", ""},
		{"read-only tool removed", ", aws_read, kubectl_read]", "]", ""},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			y := strings.Replace(shippedYAML, c.old, c.new, 1)
			if y == shippedYAML {
				t.Fatalf("fixture: %q not found in the shipped file", c.old)
			}
			_, err := Parse([]byte(y))
			if c.want == "" {
				if err != nil {
					t.Fatalf("narrowing refused: %v", err)
				}
				return
			}
			if err == nil || !strings.Contains(err.Error(), c.want) {
				t.Fatalf("want an error containing %q, got %v", c.want, err)
			}
		})
	}
	// An added redaction sample is a narrowing (more secrets that must not survive).
	g := Default()
	g.Redaction.Samples = append(g.Redaction.Samples, RedactionSample{Rule: "extra", Input: "TOKEN=x", Secret: "x"})
	if err := g.Validate(); err != nil {
		t.Fatalf("an added redaction sample must be accepted: %v", err)
	}
}

func intp(n int) *int { return &n }

func scaleRunbook() *runbook.Runbook {
	return &runbook.Runbook{ID: "scale", Title: "t", Description: "d", Clouds: []string{"aws"}, Runtimes: []string{"serverless-container"},
		Environments: []string{"dev"}, Risk: runbook.RiskApproval,
		Rollback: &runbook.Rollback{Runbook: "scale", Reason: "scale back"},
		Params: []runbook.Param{{Name: "service", Type: runbook.TypeService, Required: true, Description: "s"},
			{Name: "count", Type: runbook.TypeInt, Required: true, Min: intp(1), Max: intp(4), Description: "c"}},
		Steps: []runbook.Step{{Action: "ecs.set_desired_count", With: map[string]string{"count": "$count"}},
			{Action: "ecs.wait_stable", With: map[string]string{"timeout_seconds": "300"}}}}
}

func TestValidateRunbookRefusals(t *testing.T) {
	g := Default()
	if err := g.ValidateRunbook(scaleRunbook(), nil); err != nil {
		t.Fatal(err)
	}
	cases := map[string]func(r *runbook.Runbook, g *Guardrails){
		"param range wider than the bound": func(r *runbook.Runbook, _ *Guardrails) { r.Params[1].Max = intp(10) },
		"literal outside the bound":        func(r *runbook.Runbook, _ *Guardrails) { r.Steps[1].With["timeout_seconds"] = "3600" },
		"action not allowlisted":           func(_ *runbook.Runbook, g *Guardrails) { delete(g.Actions, "ecs.set_desired_count") },
		"environment not allowed":          func(r *runbook.Runbook, _ *Guardrails) { r.Environments = []string{"dev", "perf"} },
		"no rollback":                      func(r *runbook.Runbook, _ *Guardrails) { r.Rollback = nil },
		"too many steps": func(r *runbook.Runbook, _ *Guardrails) {
			for i := 0; i < 4; i++ {
				r.Steps = append(r.Steps, r.Steps[1])
			}
		},
		"risk mapped to forbidden": func(_ *runbook.Runbook, g *Guardrails) { g.RiskTiers = map[string]string{"safe": "safe"} },
	}
	for name, mut := range cases {
		g := Default()
		r := scaleRunbook()
		mut(r, &g)
		if err := g.ValidateRunbook(r, nil); err == nil {
			t.Errorf("%s: accepted", name)
		}
	}
	cat := &runbook.Catalogue{Runbooks: []*runbook.Runbook{scaleRunbook()}}
	r := scaleRunbook()
	r.Rollback = &runbook.Rollback{Runbook: "missing", Reason: "x"}
	if err := g.ValidateRunbook(r, cat); err == nil {
		t.Error("rollback runbook outside the catalogue accepted")
	}
}

func resolved(t *testing.T, app, env, count string) *runbook.Resolved {
	t.Helper()
	cat := &runbook.Catalogue{Runbooks: []*runbook.Runbook{scaleRunbook()}}
	res, err := cat.Check(runbook.App{Name: app, Cloud: "aws", Environment: env, Services: map[string]string{"api": "serverless-container"}},
		runbook.Proposal{RunbookID: "scale", Params: map[string]string{"service": "api", "count": count}})
	if err != nil {
		t.Fatal(err)
	}
	return res
}

func TestCheckResolved(t *testing.T) {
	g := Default()
	if err := g.CheckResolved("shop", resolved(t, "shop", "dev", "2")); err != nil {
		t.Fatal(err)
	}
	var v *Violation
	if err := g.CheckResolved("other", resolved(t, "shop", "dev", "2")); !errors.As(err, &v) {
		t.Errorf("another app than the incident's must be refused: %v", err)
	}
	g.Environments.Allowed = []string{"staging"}
	if err := g.CheckResolved("shop", resolved(t, "shop", "dev", "2")); !errors.As(err, &v) {
		t.Errorf("environment outside the allowlist must be refused: %v", err)
	}
	g = Default()
	g.Actions["ecs.set_desired_count"] = Action{Bounds: map[string]Bound{"count": {Min: 1, Max: 2}}}
	if err := g.CheckResolved("shop", resolved(t, "shop", "dev", "3")); !errors.As(err, &v) {
		t.Errorf("value outside the guardrail bound must be refused: %v", err)
	}
}

func writeResult(t *testing.T, dir, id string, at time.Time, ran, hardStop bool) {
	t.Helper()
	d := filepath.Join(dir, id)
	if err := os.MkdirAll(d, 0o700); err != nil {
		t.Fatal(err)
	}
	status := "not-run"
	if ran {
		status = "ok"
	}
	b, _ := json.Marshal(map[string]any{"id": id, "started": at.Add(-time.Minute), "finished": at, "runbook": "ecs-restart-service",
		"steps": []map[string]string{{"status": status}}, "hard_stop": hardStop})
	if err := os.WriteFile(filepath.Join(d, "result.json"), b, 0o600); err != nil {
		t.Fatal(err)
	}
}

func TestCheckRate(t *testing.T) {
	now := time.Date(2026, 12, 12, 12, 0, 0, 0, time.UTC)
	g := Default()
	var v *Violation

	dir := t.TempDir()
	if d, err := g.CheckRate(dir, "", now); err != nil || d.ExecutionsLastHour != 0 {
		t.Fatalf("no history: %+v %v", d, err)
	}
	writeResult(t, dir, "triage-a", now.Add(-5*time.Minute), true, false)
	if _, err := g.CheckRate(dir, "", now); !errors.As(err, &v) || !strings.Contains(err.Error(), "cooldown") {
		t.Fatalf("cooldown must refuse: %v", err)
	}
	if _, err := g.CheckRate(dir, "", now.Add(6*time.Minute)); err != nil {
		t.Fatalf("after the cooldown: %v", err)
	}
	writeResult(t, dir, "triage-b", now.Add(-30*time.Minute), true, false)
	writeResult(t, dir, "triage-c", now.Add(-40*time.Minute), true, false)
	writeResult(t, dir, "triage-d", now.Add(-20*time.Minute), false, false) // proposal only: not counted
	if d, err := g.CheckRate(dir, "", now.Add(6*time.Minute)); !errors.As(err, &v) || d.ExecutionsLastHour != 3 {
		t.Fatalf("hourly limit must refuse: %+v %v", d, err)
	}

	dir = t.TempDir()
	writeResult(t, dir, "triage-x", now.Add(-2*time.Hour), true, true)
	d, err := g.CheckRate(dir, "", now)
	if err != nil || !d.HumanOnly {
		t.Fatalf("a recent hard stop must require a human: %+v %v", d, err)
	}
	if d, _ := g.CheckRate(dir, "", now.Add(25*time.Hour)); d.HumanOnly {
		t.Fatal("hard stop window must end")
	}

	g.Limits.MaxExecutionsPerIncident = 0
	if _, err := g.CheckRate(t.TempDir(), "", now); !errors.As(err, &v) {
		t.Fatal("max_executions_per_incident 0 must mean propose only")
	}
}

func TestRedactionSamples(t *testing.T) {
	for _, s := range shipped(t).Redaction.Samples {
		if out := remediate.Redact(s.Input); strings.Contains(out, s.Secret) {
			t.Errorf("%s: secret survives redaction: %q", s.Rule, out)
		}
	}
}

// SEC-13: a triage record that cannot be read or parsed fails closed; the current triage's own
// directory is skipped; a bad runs directory pattern is a violation too.
func TestCheckRateFailsClosedOnBadRecords(t *testing.T) {
	now := time.Date(2026, 12, 12, 12, 0, 0, 0, time.UTC)
	g := Default()
	write := func(dir, id, body string) {
		t.Helper()
		if err := os.MkdirAll(filepath.Join(dir, id), 0o700); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(filepath.Join(dir, id, "result.json"), []byte(body), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	cases := []struct {
		name    string
		setup   func(dir string)
		exclude string
		want    string // "" = allowed
	}{
		{"truncated JSON", func(dir string) { write(dir, "triage-a", `{"id":"triage-a","hard_stop":tr`) }, "", "not valid JSON"},
		{"empty file", func(dir string) { write(dir, "triage-a", ``) }, "", "not valid JSON"},
		{"unreadable (a directory)", func(dir string) {
			if err := os.MkdirAll(filepath.Join(dir, "triage-a", "result.json"), 0o700); err != nil {
				t.Fatal(err)
			}
		}, "", "unreadable"},
		{"corrupt record of the current triage is skipped", func(dir string) { write(dir, "triage-now", `{`) }, "triage-now", ""},
		{"good record next to a corrupt one", func(dir string) {
			writeResult(t, dir, "triage-old", now.Add(-3*time.Hour), true, false)
			write(dir, "triage-b", `not json`)
		}, "", "cannot be read"},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			dir := t.TempDir()
			c.setup(dir)
			_, err := g.CheckRate(dir, c.exclude, now)
			var v *Violation
			if c.want == "" {
				if err != nil {
					t.Fatalf("want no violation, got %v", err)
				}
				return
			}
			if !errors.As(err, &v) || !strings.Contains(err.Error(), c.want) {
				t.Fatalf("want violation containing %q, got %v", c.want, err)
			}
		})
	}
	var v *Violation
	if _, err := g.CheckRate(filepath.Join(t.TempDir(), "bad["), "", now); !errors.As(err, &v) {
		t.Fatalf("a bad glob pattern must be a violation: %v", err)
	}
}

// Review finding 14 Dec 2026: a runbook's risk was self-declared. Every action has a minimum
// risk (min_risk); a runbook declaring less than its actions' floor is refused by `runbooks
// validate` (ValidateRunbook) and at run time (CheckResolved, before approval).
func TestRelabelledRollbackIsRejected(t *testing.T) {
	raw, err := os.ReadFile(filepath.Join(root(t), "runbooks", "ecs-rollback-task-definition.yaml"))
	if err != nil {
		t.Fatal(err)
	}
	relabelled := strings.Replace(string(raw), "\nrisk: approval\n", "\nrisk: safe\n", 1)
	if relabelled == string(raw) {
		t.Fatal("fixture: risk line not found")
	}
	rb, err := runbook.Parse([]byte(relabelled))
	if err != nil {
		t.Fatalf("the schema alone accepts it (the floor is a guardrail): %v", err)
	}
	g := shipped(t)
	if err := g.ValidateRunbook(rb, nil); err == nil || !strings.Contains(err.Error(), "min_risk") ||
		!strings.Contains(err.Error(), "ecs.rollback_task_definition") {
		t.Fatalf("validate: relabelled rollback accepted: %v", err)
	}
	// Run time: the same runbook resolved for an incident is refused before approval.
	cat := &runbook.Catalogue{Runbooks: []*runbook.Runbook{rb}}
	res, err := cat.Check(runbook.App{Name: "shop", Cloud: "aws", Environment: "dev", Services: map[string]string{"api": "serverless-container"}},
		runbook.Proposal{RunbookID: rb.ID, Params: map[string]string{"service": "api"}})
	if err != nil {
		t.Fatal(err)
	}
	var v *Violation
	if err := g.CheckResolved("shop", res); !errors.As(err, &v) || !strings.Contains(err.Error(), "min_risk") {
		t.Fatalf("run time: relabelled rollback not refused: %v", err)
	}
	// The floor also applies when a file entry omits min_risk (the code floor stays).
	g2 := Default()
	g2.Actions["ecs.rollback_task_definition"] = Action{}
	if err := g2.ValidateRunbook(rb, nil); err == nil {
		t.Fatal("an entry without min_risk must keep the code floor")
	}
}

// Floors: changes of capacity, configuration or revision need approval; restarts and waits may
// be safe. The file may raise a floor, never lower it below the code's.
func TestActionRiskFloors(t *testing.T) {
	d := Default()
	for _, a := range []string{"ecs.rollback_task_definition", "ecs.set_desired_count", "ecs.raise_memory", "ecs.set_env",
		"k8s.scale", "k8s.rollout_undo", "lambda.raise_timeout", "lambda.raise_memory"} {
		if d.Actions[a].MinRisk != runbook.RiskApproval || CodeMinRisk(a) != runbook.RiskApproval {
			t.Errorf("%s: min_risk %q (code %q), want approval", a, d.Actions[a].MinRisk, CodeMinRisk(a))
		}
	}
	for _, a := range []string{"ecs.force_new_deployment", "k8s.rollout_restart", "ecs.wait_stable", "k8s.rollout_status", "lambda.wait_updated"} {
		if d.Actions[a].MinRisk != runbook.RiskSafe {
			t.Errorf("%s: min_risk %q, want safe", a, d.Actions[a].MinRisk)
		}
	}
	if CodeMinRisk("ecs.some_future_action") != runbook.RiskApproval {
		t.Error("an action without a code floor must default to approval")
	}
	for name, y := range map[string]string{
		"floor lowered":    "actions: {k8s.rollout_undo: {min_risk: safe}}",
		"unknown floor":    "actions: {k8s.rollout_undo: {min_risk: none}}",
		"missing min_risk": "actions: {k8s.rollout_undo: {}}",
	} {
		if _, err := Parse([]byte("version: 1\n" + y)); err == nil || !strings.Contains(err.Error(), "min_risk") {
			t.Errorf("%s: %v", name, err)
		}
	}
	// Raising a floor is allowed: a restart may require approval in a stricter file.
	g := Default()
	a := g.Actions["ecs.force_new_deployment"]
	a.MinRisk = runbook.RiskApproval
	g.Actions["ecs.force_new_deployment"] = a
	if err := g.Validate(); err != nil {
		t.Fatalf("raising a floor must be accepted: %v", err)
	}
	cat, err := runbook.Load(filepath.Join(root(t), "runbooks"))
	if err != nil {
		t.Fatal(err)
	}
	if err := g.ValidateRunbook(cat.Get("ecs-restart-service"), cat); err == nil {
		t.Fatal("a safe restart must be refused once the file raises its floor")
	}
}
