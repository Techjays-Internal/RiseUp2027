// Package runbook is the catalogue of approved remediation runbooks (runbooks/*.yaml) and the
// only way triage may change a running deployment. A runbook is data: an id, where it may run
// (clouds, runtimes, environments), its risk, bounded parameters and a list of steps. Each step
// names a built-in, typed action implemented in Go (actions.go); there is no shell, no template
// language and no free-form command, so the AI can choose a runbook and its parameters but never
// what is executed.
package runbook

import (
	"bytes"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"sort"
	"strconv"
	"strings"

	"gopkg.in/yaml.v3"
)

// Risk levels. A safe runbook only restarts or reschedules what is already deployed; it may be
// auto-approved in dev when runbooks.auto_approve_safe_in_dev is set. Everything else needs a human.
const (
	RiskSafe     = "safe"
	RiskApproval = "approval"
)

// Parameter types.
const (
	TypeInt     = "int"
	TypeString  = "string"
	TypeEnum    = "enum"
	TypeService = "service" // a service of the app whose runtime the runbook supports
)

// ServiceParam is the parameter every runbook has: the service it acts on.
const ServiceParam = "service"

// Runtimes runbooks can target (a subset of spec.Runtimes: VMs have no runbooks).
var Runtimes = []string{"serverless-container", "kubernetes", "function"}

// Param is one bounded input of a runbook.
type Param struct {
	Name        string   `yaml:"name" json:"name"`
	Type        string   `yaml:"type" json:"type"`
	Description string   `yaml:"description" json:"description"`
	Required    bool     `yaml:"required" json:"required"`
	Min         *int     `yaml:"min,omitempty" json:"min,omitempty"`
	Max         *int     `yaml:"max,omitempty" json:"max,omitempty"`
	Allowed     []string `yaml:"allowed,omitempty" json:"allowed,omitempty"`
	Pattern     string   `yaml:"pattern,omitempty" json:"pattern,omitempty"`
}

// Step is one built-in action. With maps the action's arguments to literals or to "$param".
type Step struct {
	Action string            `yaml:"action" json:"action"`
	With   map[string]string `yaml:"with,omitempty" json:"with,omitempty"`
}

// Runbook is one catalogue entry.
type Runbook struct {
	ID           string   `yaml:"id" json:"id"`
	Title        string   `yaml:"title" json:"title"`
	Description  string   `yaml:"description" json:"description"`
	Clouds       []string `yaml:"clouds" json:"clouds"`
	Runtimes     []string `yaml:"runtimes" json:"runtimes"`
	Environments []string `yaml:"environments" json:"environments"`
	Risk         string   `yaml:"risk" json:"risk"`
	Params       []Param  `yaml:"params" json:"params"`
	Steps        []Step   `yaml:"steps" json:"steps"`
	// Rollback says how the change is undone: another catalogue runbook, or none with a reason.
	// templates/guardrails.yaml (require_rollback) makes it mandatory.
	Rollback *Rollback `yaml:"rollback,omitempty" json:"rollback,omitempty"`
	File     string    `yaml:"-" json:"-"`
}

// Rollback is a runbook's undo: exactly one of Runbook (a catalogue runbook id) or None, and
// always a reason the approver can read.
type Rollback struct {
	Runbook string `yaml:"runbook,omitempty" json:"runbook,omitempty"`
	None    bool   `yaml:"none,omitempty" json:"none,omitempty"`
	Reason  string `yaml:"reason" json:"reason"`
}

// Catalogue is the validated set of runbooks, sorted by id.
type Catalogue struct {
	Runbooks []*Runbook
}

var idRx = regexp.MustCompile(`^[a-z0-9]+(-[a-z0-9]+)*$`)
var paramRx = regexp.MustCompile(`^[a-z][a-z0-9_]*$`)

// Load reads and validates every runbooks/*.yaml in dir. Any invalid file fails the whole load:
// a half-loaded catalogue could silently drop the runbook an engineer expects to be there.
func Load(dir string) (*Catalogue, error) {
	files, err := filepath.Glob(filepath.Join(dir, "*.yaml"))
	if err != nil {
		return nil, err
	}
	if len(files) == 0 {
		return nil, fmt.Errorf("no runbooks in %s", dir)
	}
	c := &Catalogue{}
	seen := map[string]string{}
	var errs []error
	for _, f := range files {
		rb, err := parseFile(f)
		if err != nil {
			errs = append(errs, err)
			continue
		}
		if prev, dup := seen[rb.ID]; dup {
			errs = append(errs, fmt.Errorf("%s: id %q is already defined in %s", filepath.Base(f), rb.ID, filepath.Base(prev)))
			continue
		}
		seen[rb.ID] = f
		c.Runbooks = append(c.Runbooks, rb)
	}
	for _, rb := range c.Runbooks {
		if rb.Rollback != nil && rb.Rollback.Runbook != "" && seen[rb.Rollback.Runbook] == "" {
			errs = append(errs, fmt.Errorf("%s: rollback.runbook %q is not in the catalogue", filepath.Base(rb.File), rb.Rollback.Runbook))
		}
	}
	if len(errs) > 0 {
		return nil, errors.Join(errs...)
	}
	sort.Slice(c.Runbooks, func(i, j int) bool { return c.Runbooks[i].ID < c.Runbooks[j].ID })
	return c, nil
}

func parseFile(path string) (*Runbook, error) {
	b, err := os.ReadFile(path) // #nosec G304 -- runbook catalogue file under runbooks/
	if err != nil {
		return nil, err
	}
	rb, err := Parse(b)
	if err != nil {
		return nil, fmt.Errorf("%s: %w", filepath.Base(path), err)
	}
	if want := strings.TrimSuffix(filepath.Base(path), ".yaml"); rb.ID != want {
		return nil, fmt.Errorf("%s: id %q must match the file name", filepath.Base(path), rb.ID)
	}
	rb.File = path
	return rb, nil
}

// Parse decodes and validates one runbook. Unknown fields are errors, so a typo such as
// `maximum:` instead of `max:` cannot silently remove a limit.
func Parse(b []byte) (*Runbook, error) {
	dec := yaml.NewDecoder(bytes.NewReader(b))
	dec.KnownFields(true)
	rb := &Runbook{}
	if err := dec.Decode(rb); err != nil {
		return nil, fmt.Errorf("invalid YAML: %w", err)
	}
	return rb, rb.Validate()
}

// Get returns the runbook with id, or nil.
func (c *Catalogue) Get(id string) *Runbook {
	for _, r := range c.Runbooks {
		if r.ID == id {
			return r
		}
	}
	return nil
}

// Param returns the parameter called name, or nil.
func (r *Runbook) Param(name string) *Param {
	for i := range r.Params {
		if r.Params[i].Name == name {
			return &r.Params[i]
		}
	}
	return nil
}

// Validate checks a runbook's structure, its parameters' limits and every step against the
// built-in action registry.
func (r *Runbook) Validate() error {
	var errs []string
	add := func(f string, a ...any) { errs = append(errs, fmt.Sprintf(f, a...)) }
	r.validateHeader(add)
	names := r.validateParams(add)
	r.validateSteps(names, add)
	if len(errs) > 0 {
		return fmt.Errorf("runbook %q: %s", r.ID, strings.Join(errs, "; "))
	}
	return nil
}

// validateHeader checks the id, title, clouds, runtimes, environments, risk and rollback.
func (r *Runbook) validateHeader(add func(string, ...any)) {
	if !idRx.MatchString(r.ID) {
		add("id %q must be lowercase kebab-case", r.ID)
	}
	if strings.TrimSpace(r.Title) == "" || strings.TrimSpace(r.Description) == "" {
		add("title and description are required")
	}
	if len(r.Clouds) == 0 {
		add("clouds is required")
	}
	for _, c := range r.Clouds {
		if c != "aws" && c != "gcp" {
			add("cloud %q: use aws or gcp", c)
		}
	}
	if len(r.Runtimes) == 0 {
		add("runtimes is required")
	}
	for _, rt := range r.Runtimes {
		if !slices.Contains(Runtimes, rt) {
			add("runtime %q: use one of %s", rt, strings.Join(Runtimes, ", "))
		}
	}
	if len(r.Environments) == 0 {
		add("environments is required (list every environment the runbook may run in)")
	}
	for _, e := range r.Environments {
		if !idRx.MatchString(e) {
			add("environment %q is not a valid name", e)
		}
	}
	if r.Risk != RiskSafe && r.Risk != RiskApproval {
		add("risk %q: use %s or %s", r.Risk, RiskSafe, RiskApproval)
	}
	if rb := r.Rollback; rb != nil {
		switch {
		case rb.None == (rb.Runbook != ""):
			add("rollback: give exactly one of runbook: <id> or none: true")
		case rb.Runbook != "" && !idRx.MatchString(rb.Runbook):
			add("rollback.runbook %q is not a runbook id", rb.Runbook)
		}
		if strings.TrimSpace(rb.Reason) == "" {
			add("rollback.reason is required (the approver reads how the change is undone)")
		}
	}
}

// validateParams checks every parameter's type and limits (exactly one service parameter) and
// returns the parameters by name.
func (r *Runbook) validateParams(add func(string, ...any)) map[string]*Param {
	names := map[string]*Param{}
	services := 0
	for i := range r.Params {
		p := &r.Params[i]
		if !paramRx.MatchString(p.Name) {
			add("param %q: name must be snake_case", p.Name)
		}
		if names[p.Name] != nil {
			add("param %q is defined twice", p.Name)
		}
		names[p.Name] = p
		if strings.TrimSpace(p.Description) == "" {
			add("param %q: description is required (the AI and the approver read it)", p.Name)
		}
		switch p.Type {
		case TypeInt:
			// Every integer is bounded: the policy can only enforce limits that exist.
			if p.Min == nil || p.Max == nil || *p.Min > *p.Max {
				add("param %q: int needs min and max (min <= max)", p.Name)
			}
		case TypeEnum:
			if len(p.Allowed) == 0 {
				add("param %q: enum needs allowed values", p.Name)
			}
		case TypeString:
			if p.Pattern == "" {
				add("param %q: string needs a pattern that bounds its values", p.Name)
			} else if _, err := regexp.Compile(p.Pattern); err != nil {
				add("param %q: pattern: %v", p.Name, err)
			}
		case TypeService:
			services++
			if p.Name != ServiceParam || !p.Required {
				add("param %q: the service parameter must be named %q and required", p.Name, ServiceParam)
			}
			// Optional: a pattern limits the runbook to services with matching names (for
			// example model servers only); the policy and eligibility both enforce it.
			if p.Pattern != "" {
				if _, err := regexp.Compile(p.Pattern); err != nil {
					add("param %q: pattern: %v", p.Name, err)
				}
			}
		default:
			add("param %q: type %q: use int, string, enum or service", p.Name, p.Type)
		}
		if p.Type != TypeInt && (p.Min != nil || p.Max != nil) {
			add("param %q: min/max only apply to int", p.Name)
		}
		if p.Type != TypeEnum && len(p.Allowed) > 0 {
			add("param %q: allowed only applies to enum", p.Name)
		}
		if p.Type != TypeString && p.Type != TypeService && p.Pattern != "" {
			add("param %q: pattern only applies to string and service", p.Name)
		}
	}
	if services != 1 {
		add("exactly one parameter of type service (named %q) is required: every runbook acts on one service", ServiceParam)
	}
	return names
}

// validateSteps checks every step against the built-in action registry, and that every runtime
// and parameter is used by a step.
func (r *Runbook) validateSteps(names map[string]*Param, add func(string, ...any)) {
	if len(r.Steps) == 0 {
		add("steps is required")
	}
	used := map[string]bool{ServiceParam: true}
	stepRuntimes := map[string]bool{}
	for i, s := range r.Steps {
		r.validateStep(i, s, names, used, stepRuntimes, add)
	}
	for _, rt := range r.Runtimes {
		if len(stepRuntimes) > 0 && !stepRuntimes[rt] {
			add("runtime %s is listed but no step acts on it", rt)
		}
	}
	for _, p := range r.Params {
		if !used[p.Name] {
			add("param %q is not used by any step", p.Name)
		}
	}
}

// validateStep checks one step: a known action for a listed runtime, its arguments bound to
// parameters of the right type (enums only narrow the action's allowlist), and no extra arguments.
func (r *Runbook) validateStep(i int, s Step, names map[string]*Param, used, stepRuntimes map[string]bool, add func(string, ...any)) {
	a, ok := actions[s.Action]
	if !ok {
		add("step %d: unknown action %q (built-in actions: %s)", i+1, s.Action, strings.Join(ActionNames(), ", "))
		return
	}
	stepRuntimes[a.runtime] = true
	if !slices.Contains(r.Runtimes, a.runtime) {
		add("step %d: action %s is for runtime %s, which this runbook does not list", i+1, s.Action, a.runtime)
	}
	for name, kind := range a.args {
		v, ok := s.With[name]
		if !ok {
			add("step %d: action %s needs argument %q", i+1, s.Action, name)
			continue
		}
		if ref, isRef := strings.CutPrefix(v, "$"); isRef {
			p := names[ref]
			switch {
			case p == nil:
				add("step %d: argument %s refers to unknown param %q", i+1, name, ref)
			case kind == TypeInt && p.Type != TypeInt:
				add("step %d: argument %s needs an int param, %q is %s", i+1, name, ref, p.Type)
			case kind == TypeInt && !p.Required:
				add("step %d: argument %s uses optional param %q; int arguments need a required param", i+1, name, ref)
			case kind == TypeEnum && p.Type != TypeEnum:
				add("step %d: argument %s needs an enum param, %q is %s", i+1, name, ref, p.Type)
			case kind == TypeEnum && !p.Required:
				add("step %d: argument %s uses optional param %q; enum arguments need a required param", i+1, name, ref)
			case kind == TypeEnum:
				// The runbook may narrow the action's allowlist, never widen it.
				for _, v := range p.Allowed {
					if !slices.Contains(a.enums[name], v) {
						add("step %d: param %q allows %q, which action %s does not accept for %s (allowed: %s)", i+1, ref, v, s.Action, name, strings.Join(a.enums[name], ", "))
					}
				}
			}
			used[ref] = true
		} else if kind == TypeInt {
			if _, err := strconv.Atoi(v); err != nil {
				add("step %d: argument %s must be an integer, got %q", i+1, name, v)
			}
		} else if kind == TypeEnum && !slices.Contains(a.enums[name], v) {
			add("step %d: argument %s=%q is not one of %s", i+1, name, v, strings.Join(a.enums[name], ", "))
		}
	}
	for name := range s.With {
		if _, ok := a.args[name]; !ok {
			add("step %d: action %s has no argument %q", i+1, s.Action, name)
		}
	}
}

// Limits describes a parameter's bounds for people and the AI, e.g. "int 1..4".
func (p Param) Limits() string {
	switch p.Type {
	case TypeInt:
		return fmt.Sprintf("int %d..%d", *p.Min, *p.Max)
	case TypeEnum:
		return "one of " + strings.Join(p.Allowed, "|")
	case TypeString:
		return "string matching " + p.Pattern
	case TypeService:
		if p.Pattern != "" {
			return "a service of the app whose name matches " + p.Pattern
		}
		return "a service of the app"
	}
	return p.Type
}

// App is what the policy needs to know about the deployment a proposal targets.
type App struct {
	Name        string
	Cloud       string            // aws | gcp
	Environment string            // dev, staging, prod, ...
	Services    map[string]string // service name => effective runtime
}

// Proposal is a runbook choice with its parameters, as strings (the form the AI returns).
type Proposal struct {
	RunbookID string            `json:"runbook_id"`
	Params    map[string]string `json:"params"`
}

// Resolved is a proposal that passed the policy: the runbook, the service it acts on and the
// typed parameter values. Only a Resolved can be prepared and executed.
type Resolved struct {
	Runbook *Runbook
	App     App
	Service string
	Runtime string
	Ints    map[string]int
	Strings map[string]string
}

// PolicyError explains why a proposal may not run. It is never downgraded to a warning:
// an out-of-policy proposal is rejected, not executed "as close as possible".
type PolicyError struct{ Reason string }

func (e *PolicyError) Error() string { return "rejected by runbook policy: " + e.Reason }

func reject(f string, a ...any) error { return &PolicyError{Reason: fmt.Sprintf(f, a...)} }

// Eligible lists the runbooks that may run for app: right cloud, allowed environment and at
// least one service on a supported runtime. These are the only ids offered to the AI.
func (c *Catalogue) Eligible(app App) []*Runbook {
	var out []*Runbook
	for _, r := range c.Runbooks {
		if !slices.Contains(r.Clouds, app.Cloud) || !slices.Contains(r.Environments, app.Environment) {
			continue
		}
		if len(r.Services(app)) > 0 {
			out = append(out, r)
		}
	}
	return out
}

// Services returns the app's services the runbook can act on (supported runtime and, when the
// service parameter has a pattern, a matching name), sorted.
func (r *Runbook) Services(app App) []string {
	var out []string
	for name, rt := range app.Services {
		if slices.Contains(r.Runtimes, rt) && r.serviceNameOK(name) {
			out = append(out, name)
		}
	}
	sort.Strings(out)
	return out
}

// serviceNameOK reports whether name satisfies the service parameter's pattern (if any).
func (r *Runbook) serviceNameOK(name string) bool {
	p := r.Param(ServiceParam)
	return p == nil || p.Pattern == "" || fullMatch(p.Pattern, name)
}

// fullMatch matches v against the whole of pattern (patterns are anchored).
func fullMatch(pattern, v string) bool {
	rx, err := regexp.Compile(`^(?:` + pattern + `)$`)
	return err == nil && rx.MatchString(v)
}

// Check applies the policy: the runbook exists, matches the app's cloud, environment and the
// service's runtime, every required parameter is present, no unknown parameter is given, and
// every value is inside its limits.
func (c *Catalogue) Check(app App, p Proposal) (*Resolved, error) {
	r := c.Get(p.RunbookID)
	if r == nil {
		return nil, reject("runbook %q is not in the catalogue", p.RunbookID)
	}
	if !slices.Contains(r.Clouds, app.Cloud) {
		return nil, reject("runbook %s supports %s, not %s", r.ID, strings.Join(r.Clouds, ", "), app.Cloud)
	}
	if !slices.Contains(r.Environments, app.Environment) {
		return nil, reject("runbook %s is not allowed in environment %q (allowed: %s)", r.ID, app.Environment, strings.Join(r.Environments, ", "))
	}
	for name := range p.Params {
		if r.Param(name) == nil {
			return nil, reject("runbook %s has no parameter %q", r.ID, name)
		}
	}
	res := &Resolved{Runbook: r, App: app, Ints: map[string]int{}, Strings: map[string]string{}}
	for _, prm := range r.Params {
		v, given := p.Params[prm.Name]
		v = strings.TrimSpace(v)
		if !given || v == "" {
			if prm.Required {
				return nil, reject("runbook %s needs parameter %q (%s)", r.ID, prm.Name, prm.Limits())
			}
			continue
		}
		switch prm.Type {
		case TypeService:
			rt, ok := app.Services[v]
			if !ok {
				return nil, reject("service %q is not a service of %s", v, app.Name)
			}
			if !slices.Contains(r.Runtimes, rt) {
				return nil, reject("runbook %s acts on %s services; %s runs on %s", r.ID, strings.Join(r.Runtimes, ", "), v, rt)
			}
			if !r.serviceNameOK(v) {
				return nil, reject("runbook %s acts only on services whose name matches %s; %q does not", r.ID, prm.Pattern, v)
			}
			res.Service, res.Runtime = v, rt
			res.Strings[prm.Name] = v
		case TypeInt:
			n, err := strconv.Atoi(v)
			if err != nil {
				return nil, reject("parameter %s must be an integer, got %q", prm.Name, v)
			}
			if n < *prm.Min || n > *prm.Max {
				return nil, reject("parameter %s=%d is outside its limits %d..%d", prm.Name, n, *prm.Min, *prm.Max)
			}
			res.Ints[prm.Name] = n
		case TypeEnum:
			if !slices.Contains(prm.Allowed, v) {
				return nil, reject("parameter %s=%q is not one of %s", prm.Name, v, strings.Join(prm.Allowed, ", "))
			}
			res.Strings[prm.Name] = v
		case TypeString:
			if !fullMatch(prm.Pattern, v) {
				return nil, reject("parameter %s=%q does not match %s", prm.Name, v, prm.Pattern)
			}
			res.Strings[prm.Name] = v
		}
	}
	return res, nil
}

// arg resolves a step argument: a literal, or "$param" from the resolved values.
func (r *Resolved) arg(s Step, name string) string {
	v := s.With[name]
	if ref, ok := strings.CutPrefix(v, "$"); ok {
		if n, ok := r.Ints[ref]; ok {
			return strconv.Itoa(n)
		}
		return r.Strings[ref]
	}
	return v
}

func (r *Resolved) intArg(s Step, name string) int {
	n, _ := strconv.Atoi(r.arg(s, name)) // validated at load time and by Check
	return n
}

// ParamsText renders the values for summaries, in declaration order: "service=api count=2".
func (r *Resolved) ParamsText() string {
	var parts []string
	for _, p := range r.Runbook.Params {
		if v, ok := r.Ints[p.Name]; ok {
			parts = append(parts, fmt.Sprintf("%s=%d", p.Name, v))
		} else if v, ok := r.Strings[p.Name]; ok {
			parts = append(parts, p.Name+"="+v)
		}
	}
	return strings.Join(parts, " ")
}
