// Package guardrails loads and enforces templates/guardrails.yaml: the limits every runbook
// execution must stay inside, on top of the runbook catalogue's own validation and policy
// (internal/runbook). It is a reusable asset: a new service copies the file and tightens it.
//
// Enforced here:
//   - action allowlist and per-argument bounds / enum allowlists (ValidateRunbook at catalogue
//     validation, CheckResolved before approval);
//   - a minimum risk per action (min_risk): a runbook declaring a lower risk than any of its
//     actions' floor is refused (ValidateRunbook, so `runbooks validate`, triage start and
//     CheckResolved at run time). The file may raise a floor, never lower it below CodeMinRisk;
//   - blast radius: steps per runbook, one service per execution, the incident's app only;
//   - allowed environments;
//   - rollback declared by every runbook (require_rollback);
//   - rate limits per app (executions per hour, cooldown) and per incident, counted from the
//     triage records in .infra-pilot/runs/<app>/triage-*/result.json (CheckRate);
//   - hard stop: a failed step or a failed re-verify stops the run and escalates; for the next
//     hard_stop.human_only_hours only a typed human approval may run a runbook for that app
//     (CheckRate returns HumanOnly);
//   - read-only investigation tool allowlist (ReadOnlyTool).
//
// The file can only narrow: Default() (equal to the shipped file, tested) is the ceiling, and
// Validate refuses every value that widens it (checkCeiling: actions, min_risk, int bounds, enum
// values, forbidden_actions, blast radius, rate limits, cooldown, environments, risk tiers,
// require_rollback, hard stop, read-only tools, redaction samples). Load goes through Validate,
// so triage, `runbooks validate` and `runbooks preview` all apply the same check.
package guardrails

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"slices"
	"sort"
	"strconv"
	"strings"
	"time"

	"gopkg.in/yaml.v3"

	"infra-pilot/internal/runbook"
)

// Bound is an inclusive integer range.
type Bound struct {
	Min int `yaml:"min" json:"min"`
	Max int `yaml:"max" json:"max"`
}

// Action is the allowlist entry of one built-in action.
type Action struct {
	// MinRisk is the lowest runbook risk that may contain this action (safe or approval).
	MinRisk string              `yaml:"min_risk" json:"min_risk"`
	Bounds  map[string]Bound    `yaml:"bounds,omitempty" json:"bounds,omitempty"`
	Enums   map[string][]string `yaml:"enums,omitempty" json:"enums,omitempty"`
}

// BlastRadius limits what one execution can touch.
type BlastRadius struct {
	ServicesPerExecution int    `yaml:"services_per_execution"`
	MaxStepsPerRunbook   int    `yaml:"max_steps_per_runbook"`
	Scope                string `yaml:"scope"` // incident-app
}

// Limits are the rate limits.
type Limits struct {
	MaxExecutionsPerIncident   int `yaml:"max_executions_per_incident"`
	MaxExecutionsPerAppPerHour int `yaml:"max_executions_per_app_per_hour"`
	CooldownMinutes            int `yaml:"cooldown_minutes"`
}

// Environments restricts where runbooks may run.
type Environments struct {
	Allowed []string `yaml:"allowed"`
}

// HardStop says when a run stops and escalates.
type HardStop struct {
	OnFailedStep     bool `yaml:"on_failed_step"`
	OnFailedReverify bool `yaml:"on_failed_reverify"`
	HumanOnlyHours   int  `yaml:"human_only_hours"`
}

// Redaction documents the redaction contract; every sample must be redacted by the evidence
// redactor (internal/remediate.Redact), which the tests check.
type Redaction struct {
	Enforced string            `yaml:"enforced_by"`
	Samples  []RedactionSample `yaml:"samples"`
}

// RedactionSample is one input and the secret that must not survive redaction.
type RedactionSample struct {
	Rule   string `yaml:"rule"`
	Input  string `yaml:"input"`
	Secret string `yaml:"secret"`
}

// Guardrails is templates/guardrails.yaml.
type Guardrails struct {
	Version          int               `yaml:"version"`
	Actions          map[string]Action `yaml:"actions"`
	ForbiddenActions []string          `yaml:"forbidden_actions"`
	BlastRadius      BlastRadius       `yaml:"blast_radius"`
	Limits           Limits            `yaml:"limits"`
	Environments     Environments      `yaml:"environments"`
	// RiskTiers maps a runbook risk to its approval tier in approval-policy.yaml.
	RiskTiers       map[string]string `yaml:"risk_tiers"`
	RequireRollback bool              `yaml:"require_rollback"`
	HardStop        HardStop          `yaml:"hard_stop"`
	ReadOnlyTools   []string          `yaml:"read_only_tools"`
	Redaction       Redaction         `yaml:"redaction"`
}

func b(min, max int) Bound { return Bound{Min: min, Max: max} }

// safeActions are the only actions whose code floor is risk safe: waits and polls (they change
// nothing) and restarts of what already runs (same task definition / pod template). Every other
// action, including any future one, changes capacity, configuration or the running revision and
// needs at least risk approval.
var safeActions = map[string]bool{
	"ecs.force_new_deployment": true, "k8s.rollout_restart": true,
	"ecs.wait_stable": true, "k8s.rollout_status": true, "lambda.wait_updated": true,
}

// CodeMinRisk is the floor the code puts under an action's min_risk (the file may only raise it).
func CodeMinRisk(action string) string {
	if safeActions[action] {
		return runbook.RiskSafe
	}
	return runbook.RiskApproval
}

// riskRank orders the runbook risks (an unknown risk ranks highest, so it never passes a floor
// check by accident; the schema rejects it anyway).
func riskRank(r string) int {
	switch r {
	case runbook.RiskSafe:
		return 0
	case runbook.RiskApproval:
		return 1
	}
	return 2
}

// minRisk is the effective floor of an action: the higher of the file's and the code's.
func (g *Guardrails) minRisk(action string) string {
	floor := CodeMinRisk(action)
	if a, ok := g.Actions[action]; ok && riskRank(a.MinRisk) == 1 && riskRank(floor) < 1 {
		floor = a.MinRisk
	}
	return floor
}

func act(minRisk string) Action { return Action{MinRisk: minRisk} }

// Default is the built-in guardrails, identical to templates/guardrails.yaml (tested). The
// bounds equal the limits the catalogue enforced before the file existed (runbook params and the
// literal caps in runbooks/*.yaml, runbook.RouteEnvNames/RouteEnvValues): no regression.
func Default() Guardrails {
	return Guardrails{
		Version: 1,
		Actions: map[string]Action{
			"ecs.force_new_deployment":     act(runbook.RiskSafe),
			"ecs.set_desired_count":        {MinRisk: runbook.RiskApproval, Bounds: map[string]Bound{"count": b(1, 4)}},
			"ecs.rollback_task_definition": act(runbook.RiskApproval),
			"ecs.raise_memory":             {MinRisk: runbook.RiskApproval, Bounds: map[string]Bound{"memory_mib": b(512, 4096), "max_factor": b(1, 2), "cap_mib": b(512, 4096)}},
			"ecs.set_env":                  {MinRisk: runbook.RiskApproval, Enums: map[string][]string{"name": {"LLM_PRIMARY_ROUTE", "LLM_FALLBACK_ROUTE"}, "value": {"local", "hosted"}}},
			"ecs.wait_stable":              {MinRisk: runbook.RiskSafe, Bounds: map[string]Bound{"timeout_seconds": b(30, 900)}},
			"k8s.rollout_restart":          act(runbook.RiskSafe),
			"k8s.scale":                    {MinRisk: runbook.RiskApproval, Bounds: map[string]Bound{"replicas": b(1, 4)}},
			"k8s.rollout_undo":             act(runbook.RiskApproval),
			"k8s.rollout_status":           {MinRisk: runbook.RiskSafe, Bounds: map[string]Bound{"timeout_seconds": b(30, 900)}},
			"lambda.raise_timeout":         {MinRisk: runbook.RiskApproval, Bounds: map[string]Bound{"timeout_seconds": b(3, 300), "cap_seconds": b(3, 300)}},
			"lambda.raise_memory":          {MinRisk: runbook.RiskApproval, Bounds: map[string]Bound{"memory_mb": b(128, 3008), "max_factor": b(1, 2), "cap_mb": b(128, 3008)}},
			"lambda.wait_updated":          act(runbook.RiskSafe),
		},
		ForbiddenActions: []string{"delete", "terminate", "destroy", "detach", "iam", "secret", "shell", "exec"},
		BlastRadius:      BlastRadius{ServicesPerExecution: 1, MaxStepsPerRunbook: 4, Scope: "incident-app"},
		Limits:           Limits{MaxExecutionsPerIncident: 1, MaxExecutionsPerAppPerHour: 3, CooldownMinutes: 10},
		Environments:     Environments{Allowed: []string{"dev", "staging", "prod"}},
		RiskTiers:        map[string]string{runbook.RiskSafe: "safe", runbook.RiskApproval: "approval"},
		RequireRollback:  true,
		HardStop:         HardStop{OnFailedStep: true, OnFailedReverify: true, HumanOnlyHours: 24},
		ReadOnlyTools:    []string{"check_health", "service_spec", "service_evidence", "service_logs", "service_metrics", "recent_changes", "aws_read", "kubectl_read"},
		Redaction: Redaction{Enforced: "internal/remediate/remediate.go Redact (every investigation tool result and all evidence sent to the AI)",
			Samples: []RedactionSample{
				{Rule: "secret key=value", Input: "DB_PASSWORD=example-not-a-real-password", Secret: "example-not-a-real-password"},
				{Rule: "secret JSON field", Input: `{"SecretString": "example-secret-value"}`, Secret: "example-secret-value"},
				{Rule: "credentials in a URL", Input: "postgres://app:example-pass@db.internal:5432/app", Secret: "example-pass"},
				{Rule: "AWS access key id", Input: "key AKIAIOSFODNN7EXAMPLE used", Secret: "AKIAIOSFODNN7EXAMPLE"},
				{Rule: "bearer token", Input: "Authorization: Bearer exampletoken1234567890", Secret: "exampletoken1234567890"},
				{Rule: "ECS environment name/value pair", Input: `{"name":"DB_PASSWORD","value":"example-env-pass"}`, Secret: "example-env-pass"},
				{Rule: "secret KEY name", Input: "LITELLM_MASTER_KEY=example-master-value", Secret: "example-master-value"},
				{Rule: "bare KEY name", Input: "MASTER_KEY=example-key-value", Secret: "example-key-value"},
			}},
	}
}

// Load reads a guardrails file. A missing file gives Default (never weaker than the code); an
// invalid file is an error, never a silent fallback.
func Load(path string) (*Guardrails, error) {
	raw, err := os.ReadFile(path) // #nosec G304 -- guardrails file of the project (templates/guardrails.yaml)
	if errors.Is(err, os.ErrNotExist) {
		g := Default()
		return &g, nil
	}
	if err != nil {
		return nil, err
	}
	return Parse(raw)
}

// Parse decodes and validates a guardrails file (unknown fields are errors).
func Parse(raw []byte) (*Guardrails, error) {
	dec := yaml.NewDecoder(bytes.NewReader(raw))
	dec.KnownFields(true)
	g := &Guardrails{}
	if err := dec.Decode(g); err != nil {
		return nil, fmt.Errorf("guardrails: invalid YAML: %w", err)
	}
	return g, g.Validate()
}

// Validate checks the file itself: it may only narrow the Go action registry and the built-in
// limits of Default() (checkCeiling), never widen them.
func (g *Guardrails) Validate() error {
	var errs []string
	add := func(f string, a ...any) { errs = append(errs, fmt.Sprintf(f, a...)) }
	if g.Version != 1 {
		add("version must be 1")
	}
	if len(g.Actions) == 0 {
		add("actions (the allowlist) is required")
	}
	for name, a := range g.Actions {
		spec, ok := runbook.ActionSpecOf(name)
		if !ok {
			add("action %q is not a built-in action (built-in: %s)", name, strings.Join(runbook.ActionNames(), ", "))
			continue
		}
		switch {
		case a.MinRisk != runbook.RiskSafe && a.MinRisk != runbook.RiskApproval:
			add("action %s: min_risk must be %s or %s", name, runbook.RiskSafe, runbook.RiskApproval)
		case riskRank(a.MinRisk) < riskRank(CodeMinRisk(name)):
			add("action %s: min_risk %s is below the code floor %s (the file may only raise it)", name, a.MinRisk, CodeMinRisk(name))
		}
		for _, f := range g.ForbiddenActions {
			if f != "" && strings.Contains(name, f) {
				add("action %q matches forbidden_actions entry %q", name, f)
			}
		}
		for arg, bd := range a.Bounds {
			if spec.Args[arg] != runbook.TypeInt {
				add("action %s: bounds for %q, which is not an int argument", name, arg)
			}
			if bd.Min > bd.Max {
				add("action %s: %s min > max", name, arg)
			}
		}
		for arg, vals := range a.Enums {
			reg, isEnum := spec.Enums[arg]
			if !isEnum {
				add("action %s: enums for %q, which is not an enum argument", name, arg)
			}
			for _, v := range vals {
				if !slices.Contains(reg, v) {
					add("action %s: %s=%q is not accepted by the action (accepted: %s)", name, arg, v, strings.Join(reg, ", "))
				}
			}
		}
		for arg, kind := range spec.Args {
			if kind == runbook.TypeInt {
				if _, ok := a.Bounds[arg]; !ok {
					add("action %s: int argument %q needs bounds", name, arg)
				}
			}
			if kind == runbook.TypeEnum {
				if _, ok := a.Enums[arg]; !ok {
					add("action %s: enum argument %q needs an allowlist", name, arg)
				}
			}
		}
	}
	if g.BlastRadius.ServicesPerExecution != 1 {
		add("blast_radius.services_per_execution must be 1 (every runbook acts on one service)")
	}
	if g.BlastRadius.MaxStepsPerRunbook < 1 {
		add("blast_radius.max_steps_per_runbook must be >= 1")
	}
	if g.BlastRadius.Scope != "incident-app" {
		add("blast_radius.scope must be incident-app")
	}
	g.checkCeiling(add)
	if len(g.Environments.Allowed) == 0 {
		add("environments.allowed is required")
	}
	for _, r := range []string{runbook.RiskSafe, runbook.RiskApproval} {
		t := g.RiskTiers[r]
		if t != "safe" && t != "approval" && t != "forbidden" {
			add("risk_tiers.%s must be safe, approval or forbidden", r)
		}
	}
	if g.RiskTiers[runbook.RiskApproval] == "safe" {
		add("risk_tiers.approval may not map to the safe tier")
	}
	if !g.HardStop.OnFailedStep || !g.HardStop.OnFailedReverify {
		add("hard_stop.on_failed_step and hard_stop.on_failed_reverify must be true")
	}
	if len(g.ReadOnlyTools) == 0 {
		add("read_only_tools is required")
	}
	if len(errs) > 0 {
		sort.Strings(errs)
		return errors.New("guardrails: " + strings.Join(errs, "; "))
	}
	return nil
}

// tierRank orders the approval tiers from the most to the least permissive.
func tierRank(t string) int {
	switch t {
	case "safe":
		return 0
	case "approval":
		return 1
	}
	return 2 // forbidden (an unknown tier is refused by Validate and never ranks as permissive)
}

// checkCeiling refuses every value that widens Default(), the built-in ceiling: the file may
// tighten a limit, never loosen it. Each message names the field, the file's value and the
// built-in limit. Fields without a safety direction (version, redaction.enforced_by) are not
// compared here.
func (g *Guardrails) checkCeiling(add func(string, ...any)) {
	d := Default()
	wide := func(field string, file any, how string, limit any) {
		add("%s: %v %s the built-in limit %v (the file may only narrow it)", field, file, how, limit)
	}
	for _, name := range sortedKeys(g.Actions) {
		a := g.Actions[name]
		da, ok := d.Actions[name]
		if !ok {
			add("actions.%s: not on the built-in allowlist (%s); the file may only remove actions", name, strings.Join(sortedKeys(d.Actions), ", "))
			continue
		}
		if a.MinRisk != "" && riskRank(a.MinRisk) < riskRank(da.MinRisk) {
			wide("actions."+name+".min_risk", a.MinRisk, "is below", da.MinRisk)
		}
		for _, arg := range sortedKeys(a.Bounds) {
			dbd, ok := da.Bounds[arg]
			if !ok {
				continue // not an int argument: refused above
			}
			bd := a.Bounds[arg]
			if bd.Min < dbd.Min {
				wide(fmt.Sprintf("actions.%s.bounds.%s.min", name, arg), bd.Min, "is below", dbd.Min)
			}
			if bd.Max > dbd.Max {
				wide(fmt.Sprintf("actions.%s.bounds.%s.max", name, arg), bd.Max, "exceeds", dbd.Max)
			}
		}
		for _, arg := range sortedKeys(a.Enums) {
			allowed, ok := da.Enums[arg]
			if !ok {
				continue // not an enum argument: refused above
			}
			for _, v := range a.Enums[arg] {
				if !slices.Contains(allowed, v) {
					add("actions.%s.enums.%s: %q is not in the built-in allowlist [%s] (the file may only remove values)", name, arg, v, strings.Join(allowed, ", "))
				}
			}
		}
	}
	for _, f := range d.ForbiddenActions {
		if !slices.Contains(g.ForbiddenActions, f) {
			add("forbidden_actions: built-in entry %q is missing (the file may only add entries)", f)
		}
	}
	if g.BlastRadius.MaxStepsPerRunbook > d.BlastRadius.MaxStepsPerRunbook {
		wide("blast_radius.max_steps_per_runbook", g.BlastRadius.MaxStepsPerRunbook, "exceeds", d.BlastRadius.MaxStepsPerRunbook)
	}
	if l, dl := g.Limits.MaxExecutionsPerIncident, d.Limits.MaxExecutionsPerIncident; l < 0 || l > dl {
		add("limits.max_executions_per_incident: %d is outside 0 (propose only)..%d, the built-in limit (the file may only narrow it)", l, dl)
	}
	// CheckRate treats 0 as "no hourly limit", so 0 widens as well.
	if l, dl := g.Limits.MaxExecutionsPerAppPerHour, d.Limits.MaxExecutionsPerAppPerHour; l < 1 || l > dl {
		add("limits.max_executions_per_app_per_hour: %d is outside 1..%d, the built-in limit (0 means no hourly limit; the file may only narrow it)", l, dl)
	}
	if g.Limits.CooldownMinutes < d.Limits.CooldownMinutes {
		wide("limits.cooldown_minutes", g.Limits.CooldownMinutes, "is shorter than", d.Limits.CooldownMinutes)
	}
	for _, e := range g.Environments.Allowed {
		if !slices.Contains(d.Environments.Allowed, e) {
			add("environments.allowed: %q is not in the built-in list [%s] (the file may only remove environments)", e, strings.Join(d.Environments.Allowed, ", "))
		}
	}
	for _, r := range sortedKeys(g.RiskTiers) {
		dt, ok := d.RiskTiers[r]
		if !ok {
			add("risk_tiers.%s: not a runbook risk (built-in: %s)", r, strings.Join(sortedKeys(d.RiskTiers), ", "))
			continue
		}
		if t := g.RiskTiers[r]; tierRank(t) < tierRank(dt) {
			wide("risk_tiers."+r, t, "is more permissive than", dt)
		}
	}
	if d.RequireRollback && !g.RequireRollback {
		wide("require_rollback", false, "drops", true)
	}
	if g.HardStop.HumanOnlyHours < d.HardStop.HumanOnlyHours {
		wide("hard_stop.human_only_hours", g.HardStop.HumanOnlyHours, "is shorter than", d.HardStop.HumanOnlyHours)
	}
	for _, t := range g.ReadOnlyTools {
		if !slices.Contains(d.ReadOnlyTools, t) {
			add("read_only_tools: %q is not in the built-in list [%s] (the file may only remove tools)", t, strings.Join(d.ReadOnlyTools, ", "))
		}
	}
	for _, s := range d.Redaction.Samples {
		if !slices.Contains(g.Redaction.Samples, s) {
			add("redaction.samples: built-in sample %q is missing or changed (the file may only add samples)", s.Rule)
		}
	}
}

func sortedKeys[V any](m map[string]V) []string {
	keys := make([]string, 0, len(m))
	for k := range m {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	return keys
}

// TierFor returns the approval tier of a runbook risk ("forbidden" when unmapped).
func (g *Guardrails) TierFor(risk string) string {
	if t, ok := g.RiskTiers[risk]; ok {
		return t
	}
	return "forbidden"
}

// ReadOnlyTool reports whether an investigation tool is on the read-only allowlist.
func (g *Guardrails) ReadOnlyTool(name string) bool { return slices.Contains(g.ReadOnlyTools, name) }

// ValidateRunbook checks one runbook against the guardrails (the catalogue has already checked
// its schema). cat resolves rollback runbooks; nil skips that check.
func (g *Guardrails) ValidateRunbook(r *runbook.Runbook, cat *runbook.Catalogue) error {
	var errs []string
	add := func(f string, a ...any) { errs = append(errs, fmt.Sprintf(f, a...)) }
	if len(r.Steps) > g.BlastRadius.MaxStepsPerRunbook {
		add("%d steps exceed blast_radius.max_steps_per_runbook (%d)", len(r.Steps), g.BlastRadius.MaxStepsPerRunbook)
	}
	for _, e := range r.Environments {
		if !slices.Contains(g.Environments.Allowed, e) {
			add("environment %q is not in environments.allowed (%s)", e, strings.Join(g.Environments.Allowed, ", "))
		}
	}
	if g.TierFor(r.Risk) == "forbidden" {
		add("risk %q maps to the forbidden approval tier", r.Risk)
	}
	if g.RequireRollback {
		switch {
		case r.Rollback == nil:
			add("rollback is required (runbook: <id> or none: true, with a reason)")
		case r.Rollback.Runbook != "" && cat != nil && cat.Get(r.Rollback.Runbook) == nil:
			add("rollback.runbook %q is not in the catalogue", r.Rollback.Runbook)
		}
	}
	for i, s := range r.Steps {
		a, ok := g.Actions[s.Action]
		if !ok {
			add("step %d: action %s is not on the guardrails allowlist", i+1, s.Action)
			continue
		}
		if floor := g.minRisk(s.Action); riskRank(r.Risk) < riskRank(floor) {
			add("step %d: action %s has min_risk %s; the runbook declares risk %s (declare risk: %s)", i+1, s.Action, floor, r.Risk, floor)
		}
		for arg, v := range s.With {
			ref, isRef := strings.CutPrefix(v, "$")
			if bd, ok := a.Bounds[arg]; ok {
				if isRef {
					if p := r.Param(ref); p != nil && p.Min != nil && p.Max != nil && (*p.Min < bd.Min || *p.Max > bd.Max) {
						add("step %d: param %s range %d..%d exceeds the guardrail for %s.%s (%d..%d)", i+1, ref, *p.Min, *p.Max, s.Action, arg, bd.Min, bd.Max)
					}
				} else if n, err := strconv.Atoi(v); err != nil || n < bd.Min || n > bd.Max {
					add("step %d: %s.%s=%s is outside the guardrail %d..%d", i+1, s.Action, arg, v, bd.Min, bd.Max)
				}
			}
			if allowed, ok := a.Enums[arg]; ok {
				vals := []string{v}
				if isRef {
					if p := r.Param(ref); p != nil {
						vals = p.Allowed
					}
				}
				for _, x := range vals {
					if !slices.Contains(allowed, x) {
						add("step %d: %s.%s=%q is not on the guardrail allowlist (%s)", i+1, s.Action, arg, x, strings.Join(allowed, ", "))
					}
				}
			}
		}
	}
	if len(errs) > 0 {
		return fmt.Errorf("runbook %q violates the guardrails: %s", r.ID, strings.Join(errs, "; "))
	}
	return nil
}

// ValidateCatalogue checks every runbook of a catalogue.
func (g *Guardrails) ValidateCatalogue(c *runbook.Catalogue) error {
	var errs []error
	for _, r := range c.Runbooks {
		if err := g.ValidateRunbook(r, c); err != nil {
			errs = append(errs, err)
		}
	}
	return errors.Join(errs...)
}

// Violation is a guardrail refusal. Like a policy rejection, it is never downgraded.
type Violation struct{ Reason string }

func (v *Violation) Error() string { return "stopped by guardrails: " + v.Reason }

func violate(f string, a ...any) error { return &Violation{Reason: fmt.Sprintf(f, a...)} }

// CheckResolved applies the guardrails to a proposal that passed the runbook policy, before it
// is prepared or approved: scope (the incident's app), environment, allowlist and the bounds of
// the values actually passed.
func (g *Guardrails) CheckResolved(incidentApp string, r *runbook.Resolved) error {
	if r == nil || r.Runbook == nil {
		return violate("nothing resolved")
	}
	if r.App.Name != incidentApp {
		return violate("runbook targets app %q but the incident is for %q (scope: incident-app)", r.App.Name, incidentApp)
	}
	if !slices.Contains(g.Environments.Allowed, r.App.Environment) {
		return violate("environment %q is not in environments.allowed (%s)", r.App.Environment, strings.Join(g.Environments.Allowed, ", "))
	}
	if err := g.ValidateRunbook(r.Runbook, nil); err != nil {
		return violate("%v", err)
	}
	for i, s := range r.Runbook.Steps {
		a := g.Actions[s.Action]
		for arg := range s.With {
			v := r.Arg(s, arg)
			if bd, ok := a.Bounds[arg]; ok {
				n, err := strconv.Atoi(v)
				if err != nil || n < bd.Min || n > bd.Max {
					return violate("step %d: %s.%s=%s is outside %d..%d", i+1, s.Action, arg, v, bd.Min, bd.Max)
				}
			}
			if allowed, ok := a.Enums[arg]; ok && !slices.Contains(allowed, v) {
				return violate("step %d: %s.%s=%q is not allowlisted", i+1, s.Action, arg, v)
			}
		}
	}
	return nil
}

// record is what CheckRate reads from a triage result.json.
type record struct {
	ID       string    `json:"id"`
	Started  time.Time `json:"started"`
	Finished time.Time `json:"finished"`
	Runbook  string    `json:"runbook"`
	Steps    []struct {
		Status string `json:"status"`
	} `json:"steps"`
	Healed   bool `json:"healed"`
	HardStop bool `json:"hard_stop"`
}

func (r record) executed() bool {
	for _, s := range r.Steps {
		if s.Status != "not-run" {
			return true
		}
	}
	return false
}

// RateDecision is the outcome of CheckRate.
type RateDecision struct {
	ExecutionsLastHour int    `json:"executions_last_hour"`
	LastExecution      string `json:"last_execution,omitempty"`
	// HumanOnly: a recent run hard-stopped, so only a typed human approval may run a runbook.
	HumanOnly bool   `json:"human_only,omitempty"`
	Reason    string `json:"reason,omitempty"`
}

// CheckRate counts the runbook executions recorded under runsDir (.infra-pilot/runs/<app>,
// triage-*/result.json) and refuses when the hourly limit or the cooldown would be exceeded.
// exclude is the current triage id (its result is not written yet). A record that cannot be read
// or parsed fails closed (a violation): it could be the hard stop that requires a human (SEC-13).
func (g *Guardrails) CheckRate(runsDir, exclude string, now time.Time) (RateDecision, error) {
	var d RateDecision
	dirs, err := filepath.Glob(filepath.Join(runsDir, "triage-*", "result.json"))
	if err != nil {
		return d, violate("cannot list the triage records under %s (%v); a human must check the run history", runsDir, err)
	}
	var last *record
	var bad []string
	for _, f := range dirs {
		if exclude != "" && filepath.Base(filepath.Dir(f)) == exclude {
			continue
		}
		raw, err := os.ReadFile(f) // #nosec G304 -- triage records of this app
		if err != nil {
			bad = append(bad, f+" (unreadable: "+err.Error()+")")
			continue
		}
		var r record
		if err := json.Unmarshal(raw, &r); err != nil {
			bad = append(bad, f+" (not valid JSON: "+err.Error()+")")
			continue
		}
		if r.ID == exclude || !r.executed() {
			continue
		}
		at := r.Finished
		if at.IsZero() {
			at = r.Started
		}
		if now.Sub(at) < time.Hour {
			d.ExecutionsLastHour++
		}
		if r.HardStop && now.Sub(at) < time.Duration(g.HardStop.HumanOnlyHours)*time.Hour {
			d.HumanOnly = true
			d.Reason = fmt.Sprintf("%s hard-stopped (%s did not heal the app); a human must approve the next runbook until %s",
				r.ID, r.Runbook, at.Add(time.Duration(g.HardStop.HumanOnlyHours)*time.Hour).UTC().Format(time.RFC3339))
		}
		if last == nil || at.After(lastAt(last)) {
			rc := r
			last = &rc
		}
	}
	if last != nil {
		d.LastExecution = last.ID
	}
	if len(bad) > 0 {
		return d, violate("%d triage record(s) cannot be read, so the rate limit and hard-stop history are unknown: %s; repair or remove them after a human has checked them",
			len(bad), strings.Join(bad, "; "))
	}
	if g.Limits.MaxExecutionsPerIncident == 0 {
		return d, violate("limits.max_executions_per_incident is 0: triage proposes only")
	}
	if g.Limits.MaxExecutionsPerAppPerHour > 0 && d.ExecutionsLastHour >= g.Limits.MaxExecutionsPerAppPerHour {
		return d, violate("%d runbook execution(s) for this app in the last hour (limit %d); escalate to a human", d.ExecutionsLastHour, g.Limits.MaxExecutionsPerAppPerHour)
	}
	if last != nil && g.Limits.CooldownMinutes > 0 {
		cool := time.Duration(g.Limits.CooldownMinutes) * time.Minute
		if since := now.Sub(lastAt(last)); since < cool {
			return d, violate("cooldown: %s ran %s ago (cooldown %s); wait until %s or escalate", last.ID, since.Round(time.Second), cool, lastAt(last).Add(cool).UTC().Format(time.RFC3339))
		}
	}
	return d, nil
}

func lastAt(r *record) time.Time {
	if r.Finished.IsZero() {
		return r.Started
	}
	return r.Finished
}
