package approval

import (
	"bytes"
	"errors"
	"fmt"
	"os"
	"slices"
	"strings"
	"time"

	"gopkg.in/yaml.v3"
)

// Delegated approval (security finding M-12, closed 12 Dec 2026).
//
// The engineer may temporarily delegate approvals (for example for a planned live test), but a
// delegation is never a human approval and is always:
//   - explicitly scoped: a grant in approval.delegations lists the apps, environments and action
//     kinds it covers (apply, destroy, runbook, fault, auto-runbook);
//   - time-boxed: granted_at and expires_at are mandatory, the window is at most
//     delegation.max_hours (approval-policy.yaml, hard ceiling 72h), and an expired grant
//     approves nothing;
//   - recorded as method "delegated" (or "auto-runbook") with the delegator, reason, scope and
//     expiry in Record.Delegation;
//   - never valid in a production environment, whatever the configuration says;
//   - revocable by config: remove the grant or set revoked: true.
//
// INFRA_PILOT_DELEGATED_APPROVAL only activates a delegation in the shell that runs infra-pilot.
// Its format is "<app>|<expires_at RFC 3339>|<reason>". On every target, a local emulator
// included, a matching active grant in approval.delegations is also required (the variable alone
// approves nothing), with a mandatory expiry no further than delegation.max_hours ahead, and
// never for prod. The shipped configurations have no grant, so only a typed "yes" approves.

// DelegatedEnv activates a delegation for one app: "<app>|<expires_at RFC 3339>|<reason>".
const DelegatedEnv = "INFRA_PILOT_DELEGATED_APPROVAL"

// Action kinds a grant can cover.
const (
	ActionApply       = "apply"
	ActionDestroy     = "destroy"
	ActionRunbook     = VerbRunbook
	ActionFault       = VerbFault
	ActionAutoRunbook = MethodAutoRunbook // a risk "safe" runbook in dev approved without asking
	ActionAutoFix     = MethodAutoFix     // a self-healing fix round in dev applied without asking
)

// MaxDelegationHoursCeiling is the hard ceiling of a delegation window; approval-policy.yaml may
// only lower it.
const MaxDelegationHoursCeiling = 72

// alwaysForbidden are environments no delegation can ever cover (the policy may add more).
var alwaysForbidden = []string{"prod", "production"}

// Delegation is what an approval record keeps about a delegation.
type Delegation struct {
	GrantID   string    `json:"grant_id,omitempty"` // "" for an emulator-only delegation from the variable
	Delegator string    `json:"delegator"`
	Reason    string    `json:"reason"`
	Scope     string    `json:"scope"` // app=<app> env=<env> action=<action>
	ExpiresAt time.Time `json:"expires_at"`
}

// Grant is one entry of approval.delegations in infra-pilot.yaml.
type Grant struct {
	ID           string    `yaml:"id" json:"id"`
	Apps         []string  `yaml:"apps" json:"apps"`
	Environments []string  `yaml:"environments" json:"environments"`
	Actions      []string  `yaml:"actions" json:"actions"`
	Delegator    string    `yaml:"delegator" json:"delegator"`
	Reason       string    `yaml:"reason" json:"reason"`
	GrantedAt    time.Time `yaml:"granted_at" json:"granted_at"`
	ExpiresAt    time.Time `yaml:"expires_at" json:"expires_at"`
	Revoked      bool      `yaml:"revoked" json:"revoked"`
}

// Policy is the enforced part of templates/approval-policy.yaml.
type Policy struct {
	Version int `yaml:"version"`
	// Tiers maps a runbook risk to the approval methods that may approve it. "forbidden" lists
	// no method: nothing in that tier ever runs.
	Tiers      map[string]Tier  `yaml:"tiers"`
	TypedYes   TypedYes         `yaml:"typed_yes"`
	Delegation DelegationPolicy `yaml:"delegation"`
}

// Tier is one approval tier.
type Tier struct {
	Description string `yaml:"description"`
	// Approvals are the kinds of approval accepted: human, delegated, auto-runbook.
	Approvals []string `yaml:"approvals"`
}

// TypedYes documents (and pins) the human approval prompt: the exact word and a real terminal.
type TypedYes struct {
	Word       string `yaml:"word"`
	RequireTTY bool   `yaml:"require_tty"`
}

// DelegationPolicy bounds every delegation grant.
type DelegationPolicy struct {
	Enabled               bool     `yaml:"enabled"`
	Actions               []string `yaml:"actions"`
	ForbiddenEnvironments []string `yaml:"forbidden_environments"`
	MaxHours              int      `yaml:"max_hours"`
	RequireReason         bool     `yaml:"require_reason"`
	RequireDelegator      bool     `yaml:"require_delegator"`
}

// Approval kinds used in tiers.
const (
	KindHuman     = "human"
	KindDelegated = "delegated"
	KindAuto      = "auto-runbook"
)

// DefaultPolicy is the built-in policy, identical to templates/approval-policy.yaml (a test keeps
// them equal). It applies when the file is absent.
func DefaultPolicy() Policy {
	return Policy{
		Version: 1,
		Tiers: map[string]Tier{
			"safe":      {Description: "restarts or reschedules what is already deployed", Approvals: []string{KindHuman, KindDelegated, KindAuto}},
			"approval":  {Description: "changes capacity, configuration or the running revision", Approvals: []string{KindHuman, KindDelegated}},
			"forbidden": {Description: "anything outside the runbook catalogue and the guardrails allowlist", Approvals: []string{}},
		},
		TypedYes: TypedYes{Word: "yes", RequireTTY: true},
		Delegation: DelegationPolicy{
			Enabled:               true,
			Actions:               []string{ActionApply, ActionDestroy, ActionRunbook, ActionFault, ActionAutoRunbook, ActionAutoFix},
			ForbiddenEnvironments: []string{"prod", "production"},
			MaxHours:              24,
			RequireReason:         true,
			RequireDelegator:      true,
		},
	}
}

// LoadPolicy reads approval-policy.yaml. A missing file gives DefaultPolicy; an invalid file is
// an error (never silently weaker).
func LoadPolicy(path string) (Policy, error) {
	b, err := os.ReadFile(path) // #nosec G304 -- policy file of the project (templates/approval-policy.yaml)
	if errors.Is(err, os.ErrNotExist) {
		return DefaultPolicy(), nil
	}
	if err != nil {
		return Policy{}, err
	}
	dec := yaml.NewDecoder(bytes.NewReader(b))
	dec.KnownFields(true)
	var p Policy
	if err := dec.Decode(&p); err != nil {
		return Policy{}, fmt.Errorf("%s: %w", path, err)
	}
	if err := p.Validate(); err != nil {
		return Policy{}, fmt.Errorf("%s: %w", path, err)
	}
	return p, nil
}

// Validate enforces the floors a policy file can never lower.
func (p Policy) Validate() error {
	var errs []string
	if p.Version != 1 {
		errs = append(errs, "version must be 1")
	}
	for _, t := range []string{"safe", "approval", "forbidden"} {
		if _, ok := p.Tiers[t]; !ok {
			errs = append(errs, "tier "+t+" is required")
		}
	}
	for name, t := range p.Tiers {
		for _, a := range t.Approvals {
			if a != KindHuman && a != KindDelegated && a != KindAuto {
				errs = append(errs, fmt.Sprintf("tier %s: approval %q: use human, delegated or auto-runbook", name, a))
			}
		}
	}
	if f := p.Tiers["forbidden"]; len(f.Approvals) > 0 {
		errs = append(errs, "tier forbidden must accept no approval")
	}
	if a := p.Tiers["approval"]; slices.Contains(a.Approvals, KindAuto) {
		errs = append(errs, "tier approval may not be auto-approved")
	}
	if p.TypedYes.Word != "yes" || !p.TypedYes.RequireTTY {
		errs = append(errs, `typed_yes must be word "yes" with require_tty: true`)
	}
	d := p.Delegation
	for _, e := range alwaysForbidden {
		if !slices.Contains(d.ForbiddenEnvironments, e) {
			errs = append(errs, "delegation.forbidden_environments must include "+e)
		}
	}
	if d.MaxHours <= 0 || d.MaxHours > MaxDelegationHoursCeiling {
		errs = append(errs, fmt.Sprintf("delegation.max_hours must be 1..%d", MaxDelegationHoursCeiling))
	}
	for _, a := range d.Actions {
		if !slices.Contains(DefaultPolicy().Delegation.Actions, a) {
			errs = append(errs, fmt.Sprintf("delegation.actions: unknown action %q", a))
		}
	}
	if !d.RequireReason || !d.RequireDelegator {
		errs = append(errs, "delegation.require_reason and delegation.require_delegator must be true")
	}
	if len(errs) > 0 {
		return errors.New("approval policy: " + strings.Join(errs, "; "))
	}
	return nil
}

// orDefault returns p, or DefaultPolicy when p is the zero value (a Config built in code).
func (p *Policy) orDefault() Policy {
	if p == nil || p.Version == 0 {
		return DefaultPolicy()
	}
	return *p
}

// TierAllows reports whether an approval record may approve a runbook of the given risk.
func (p *Policy) TierAllows(risk string, r *Record) error {
	pol := p.orDefault()
	t, ok := pol.Tiers[risk]
	if !ok {
		t = pol.Tiers["forbidden"]
	}
	kind := KindHuman
	switch {
	case r == nil:
		return errors.New("no approval")
	case r.Method == MethodAutoRunbook:
		kind = KindAuto
	case r.Method == MethodDelegated || r.Delegation != nil:
		kind = KindDelegated
	case !IsHuman(r):
		return fmt.Errorf("approval method %q is not accepted for runbooks", r.Method)
	}
	if !slices.Contains(t.Approvals, kind) {
		return fmt.Errorf("risk %q (tier %s) does not accept a %s approval (accepted: %s)", risk, risk, kind, strings.Join(t.Approvals, ", "))
	}
	return nil
}

// forbiddenEnv reports whether no delegation may cover env.
func (p Policy) forbiddenEnv(env string) bool {
	e := strings.ToLower(strings.TrimSpace(env))
	return slices.Contains(alwaysForbidden, e) || slices.Contains(p.Delegation.ForbiddenEnvironments, e) || strings.HasPrefix(e, "prod")
}

// ValidateGrants checks every grant's shape against the policy (at config load). Expiry in the
// past is not a load error (the grant simply approves nothing); a missing expiry is.
func ValidateGrants(gs []Grant, p *Policy) error {
	pol := p.orDefault()
	var errs []string
	ids := map[string]bool{}
	for i, g := range gs {
		name := g.ID
		if name == "" {
			name = fmt.Sprintf("#%d", i+1)
			errs = append(errs, fmt.Sprintf("grant %s: id is required", name))
		}
		if ids[g.ID] {
			errs = append(errs, fmt.Sprintf("grant %s: id defined twice", name))
		}
		ids[g.ID] = true
		add := func(f string, a ...any) { errs = append(errs, "grant "+name+": "+fmt.Sprintf(f, a...)) }
		if len(g.Apps) == 0 {
			add("apps is required (no wildcard: list each app)")
		}
		for _, a := range g.Apps {
			if a == "" || a == "*" {
				add("app %q: list app names explicitly", a)
			}
		}
		if len(g.Environments) == 0 {
			add("environments is required")
		}
		for _, e := range g.Environments {
			if pol.forbiddenEnv(e) {
				add("environment %q may never be delegated", e)
			}
		}
		if len(g.Actions) == 0 {
			add("actions is required (%s)", strings.Join(pol.Delegation.Actions, ", "))
		}
		for _, a := range g.Actions {
			if !slices.Contains(pol.Delegation.Actions, a) {
				add("action %q is not delegable (allowed: %s)", a, strings.Join(pol.Delegation.Actions, ", "))
			}
		}
		if strings.TrimSpace(g.Delegator) == "" {
			add("delegator is required (who delegated)")
		}
		if strings.TrimSpace(g.Reason) == "" {
			add("reason is required")
		}
		switch {
		case g.GrantedAt.IsZero() || g.ExpiresAt.IsZero():
			add("granted_at and expires_at are required (RFC 3339); a delegation without an expiry is refused")
		case !g.ExpiresAt.After(g.GrantedAt):
			add("expires_at must be after granted_at")
		case g.ExpiresAt.Sub(g.GrantedAt) > time.Duration(pol.Delegation.MaxHours)*time.Hour:
			add("window %s exceeds delegation.max_hours (%dh)", g.ExpiresAt.Sub(g.GrantedAt), pol.Delegation.MaxHours)
		}
	}
	if len(errs) > 0 {
		return errors.New("approval.delegations: " + strings.Join(errs, "; "))
	}
	return nil
}

// ActiveGrant returns the first grant that covers action for app in env at now, or an error
// that says why none does. Revoked, expired, not-yet-valid and production grants never match.
func ActiveGrant(gs []Grant, p *Policy, action, app, env string, now time.Time) (*Grant, error) {
	pol := p.orDefault()
	if !pol.Delegation.Enabled {
		return nil, errors.New("delegation is disabled in the approval policy")
	}
	if pol.forbiddenEnv(env) {
		return nil, fmt.Errorf("environment %q is never delegated: a human must approve", env)
	}
	if !slices.Contains(pol.Delegation.Actions, action) {
		return nil, fmt.Errorf("action %q is not delegable", action)
	}
	if ValidateGrants(gs, p) != nil {
		return nil, errors.New("approval.delegations is invalid: no grant is honoured")
	}
	var why []string
	for i := range gs {
		g := &gs[i]
		switch {
		case !slices.Contains(g.Apps, app) || !slices.Contains(g.Environments, env) || !slices.Contains(g.Actions, action):
			continue
		case g.Revoked:
			why = append(why, g.ID+" is revoked")
		case now.Before(g.GrantedAt):
			why = append(why, g.ID+" is not valid before "+g.GrantedAt.Format(time.RFC3339))
		case !now.Before(g.ExpiresAt):
			why = append(why, g.ID+" expired at "+g.ExpiresAt.Format(time.RFC3339))
		default:
			return g, nil
		}
	}
	if len(why) > 0 {
		return nil, fmt.Errorf("no active delegation for %s of %s in %s: %s", action, app, env, strings.Join(why, "; "))
	}
	return nil, fmt.Errorf("no delegation grant covers %s of %s in %s (approval.delegations)", action, app, env)
}

// DelegationRequest is the context of one delegated approval attempt.
type DelegationRequest struct {
	Verb        string // apply | destroy | runbook | fault
	Environment string
	Blocked     bool
	Emulator    bool // a local emulator target (no real cloud resources)
	Grants      []Grant
	Policy      *Policy
	Now         time.Time // zero = time.Now()
}

// Delegated returns a delegated approval when DelegatedEnv is set and every rule holds. ok is
// false when the variable is not set (ask a human); when it is set, err says why it was refused.
func Delegated(r Record, q DelegationRequest) (rec *Record, ok bool, err error) {
	v := strings.TrimSpace(os.Getenv(DelegatedEnv))
	if v == "" {
		return nil, false, nil
	}
	now := q.Now
	if now.IsZero() {
		now = time.Now()
	}
	now = now.UTC()
	pol := q.Policy.orDefault()
	env := q.Environment
	if env == "" {
		env = r.Environment
	}
	parts := strings.SplitN(v, "|", 3)
	if len(parts) != 3 || strings.TrimSpace(parts[2]) == "" {
		return nil, true, fmt.Errorf("%s must be \"<app>|<expires_at RFC 3339>|<reason>\": a delegation without an expiry and a reason is refused", DelegatedEnv)
	}
	app, reason := strings.TrimSpace(parts[0]), strings.TrimSpace(parts[2])
	expires, perr := time.Parse(time.RFC3339, strings.TrimSpace(parts[1]))
	switch {
	case app != r.App:
		return nil, true, fmt.Errorf("delegated approval covers %q, not %q", app, r.App)
	case perr != nil:
		return nil, true, fmt.Errorf("%s: expires_at %q is not RFC 3339 (e.g. 2026-12-12T18:00:00Z)", DelegatedEnv, parts[1])
	case !now.Before(expires):
		return nil, true, fmt.Errorf("delegated approval expired at %s", expires.UTC().Format(time.RFC3339))
	case expires.Sub(now) > time.Duration(pol.Delegation.MaxHours)*time.Hour:
		return nil, true, fmt.Errorf("delegated approval expires %s ahead; the policy allows at most %dh", expires.Sub(now).Round(time.Minute), pol.Delegation.MaxHours)
	case !pol.Delegation.Enabled:
		return nil, true, errors.New("delegation is disabled in the approval policy")
	case pol.forbiddenEnv(env):
		return nil, true, fmt.Errorf("environment %q is never delegated: a human must approve", env)
	case !slices.Contains(pol.Delegation.Actions, q.Verb):
		return nil, true, fmt.Errorf("action %q is not delegable", q.Verb)
	case q.Blocked:
		return nil, true, ErrBlocked
	}
	d := &Delegation{Reason: reason, ExpiresAt: expires.UTC(), Scope: fmt.Sprintf("app=%s env=%s action=%s", app, env, q.Verb)}
	// Every target, a local emulator included, needs an active, scoped, expiring grant in
	// approval.delegations: the variable alone approves nothing (no-bypass review, 14 Dec 2026).
	g, gerr := ActiveGrant(q.Grants, q.Policy, q.Verb, app, env, now)
	if gerr != nil {
		where := "a real cloud"
		if q.Emulator {
			where = "an emulator target"
		}
		return nil, true, fmt.Errorf("delegated approval on %s: %w", where, gerr)
	}
	d.GrantID, d.Delegator = g.ID, g.Delegator
	if q.Emulator {
		d.Delegator += " (emulator target)"
	}
	d.Reason = g.Reason + " — " + reason
	if g.ExpiresAt.Before(d.ExpiresAt) {
		d.ExpiresAt = g.ExpiresAt.UTC()
	}
	r.Approver = "infra-pilot (delegated by " + d.Delegator + ")"
	r.ApprovedAt = now
	r.Method = MethodDelegated
	r.Reference = fmt.Sprintf("delegated by %s until %s: %s", d.Delegator, d.ExpiresAt.Format(time.RFC3339), d.Reason)
	r.Delegation = d
	return &r, true, nil
}
