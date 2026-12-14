package approval

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"reflect"
	"runtime"
	"strings"
	"testing"
	"time"
)

var t0 = time.Date(2026, 12, 12, 10, 0, 0, 0, time.UTC)

func envVal(app string, exp time.Time, reason string) string {
	return fmt.Sprintf("%s|%s|%s", app, exp.Format(time.RFC3339), reason)
}

func testGrant() Grant {
	return Grant{ID: "live-test-1", Apps: []string{"shop"}, Environments: []string{"dev", "staging"},
		Actions: []string{ActionApply, ActionRunbook}, Delegator: "engineer-a", Reason: "planned live test",
		GrantedAt: t0.Add(-time.Hour), ExpiresAt: t0.Add(5 * time.Hour)}
}

func req(verb, env string, emulator bool, gs ...Grant) DelegationRequest {
	return DelegationRequest{Verb: verb, Environment: env, Emulator: emulator, Grants: gs, Now: t0}
}

func TestDelegatedNotSet(t *testing.T) {
	t.Setenv(DelegatedEnv, "")
	if _, ok, _ := Delegated(Record{App: "shop"}, req(ActionApply, "dev", true)); ok {
		t.Fatal("no variable: must not delegate")
	}
}

// Each refusal of the M-12 hardening.
func TestDelegatedRefusals(t *testing.T) {
	r := Record{App: "shop", Fingerprint: "fp"}
	g := testGrant()
	cases := []struct {
		name string
		env  string
		q    DelegationRequest
		want string
	}{
		{"old two-part format has no expiry", "shop|authorised", req(ActionApply, "dev", true), "without an expiry"},
		{"missing reason", "shop|" + t0.Add(time.Hour).Format(time.RFC3339) + "|", req(ActionApply, "dev", true), "without an expiry and a reason"},
		{"bad expiry", "shop|tomorrow|test", req(ActionApply, "dev", true), "RFC 3339"},
		{"expired variable", envVal("shop", t0.Add(-time.Minute), "test"), req(ActionApply, "dev", true), "expired"},
		{"expiry too far ahead", envVal("shop", t0.Add(25*time.Hour), "test"), req(ActionApply, "dev", true), "at most 24h"},
		{"other app", envVal("other", t0.Add(time.Hour), "test"), req(ActionApply, "dev", true), "covers \"other\""},
		{"prod on emulator", envVal("shop", t0.Add(time.Hour), "test"), req(ActionApply, "prod", true), "never delegated"},
		{"production variant", envVal("shop", t0.Add(time.Hour), "test"), req(ActionRunbook, "prod-eu", true), "never delegated"},
		{"unknown action", envVal("shop", t0.Add(time.Hour), "test"), req("rm-rf", "dev", true), "not delegable"},
		{"emulator without grant", envVal("shop", t0.Add(time.Hour), "test"), req(ActionRunbook, "dev", true), "no delegation grant"},
		{"real cloud without grant", envVal("shop", t0.Add(time.Hour), "test"), req(ActionApply, "dev", false), "no delegation grant"},
		{"real cloud, action outside grant", envVal("shop", t0.Add(time.Hour), "test"), req(ActionDestroy, "dev", false, g), "no delegation grant"},
		{"real cloud, environment outside grant", envVal("shop", t0.Add(time.Hour), "test"), req(ActionApply, "qa", false, g), "no delegation grant"},
		{"real cloud, revoked grant", envVal("shop", t0.Add(time.Hour), "test"), req(ActionApply, "dev", false, func() Grant { x := testGrant(); x.Revoked = true; return x }()), "revoked"},
		{"real cloud, expired grant", envVal("shop", t0.Add(time.Hour), "test"), req(ActionApply, "dev", false, func() Grant {
			x := testGrant()
			x.GrantedAt, x.ExpiresAt = t0.Add(-5*time.Hour), t0.Add(-time.Minute)
			return x
		}()), "expired"},
		{"real cloud, grant without expiry", envVal("shop", t0.Add(time.Hour), "test"), req(ActionApply, "dev", false, func() Grant { x := testGrant(); x.ExpiresAt = time.Time{}; return x }()), "invalid"},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			t.Setenv(DelegatedEnv, c.env)
			rec, ok, err := Delegated(r, c.q)
			if !ok || err == nil || rec != nil {
				t.Fatalf("must be refused: rec=%+v ok=%v err=%v", rec, ok, err)
			}
			if !strings.Contains(err.Error(), c.want) {
				t.Fatalf("error %q does not mention %q", err, c.want)
			}
		})
	}
	t.Setenv(DelegatedEnv, envVal("shop", t0.Add(time.Hour), "test"))
	q := req(ActionApply, "dev", true)
	q.Blocked = true
	if _, _, err := Delegated(r, q); !errors.Is(err, ErrBlocked) {
		t.Fatalf("blocked plans are never approved: %v", err)
	}
}

// An emulator target is no exception: the variable alone is refused; within a grant the
// delegation is recorded with the grant (no-bypass review, 14 Dec 2026).
func TestDelegatedEmulatorRecorded(t *testing.T) {
	t.Setenv(DelegatedEnv, envVal("shop", t0.Add(2*time.Hour), "demo rounds 1-3"))
	if rec, ok, err := Delegated(Record{App: "shop", Fingerprint: "fp"}, req(ActionRunbook, "dev", true)); !ok || err == nil || rec != nil {
		t.Fatalf("emulator delegation without a grant must be refused: %+v %v", rec, err)
	}
	rec, ok, err := Delegated(Record{App: "shop", Fingerprint: "fp"}, req(ActionRunbook, "dev", true, testGrant()))
	if !ok || err != nil {
		t.Fatalf("emulator delegation within a grant: %v", err)
	}
	if rec.Method != MethodDelegated || rec.Delegation == nil || rec.Delegation.Reason != "planned live test — demo rounds 1-3" ||
		rec.Delegation.GrantID != "live-test-1" || !strings.Contains(rec.Delegation.Delegator, "emulator target") ||
		!rec.Delegation.ExpiresAt.Equal(t0.Add(2*time.Hour)) || !strings.Contains(rec.Delegation.Scope, "action=runbook") {
		t.Fatalf("record: %+v %+v", rec, rec.Delegation)
	}
	if IsHuman(rec) || !strings.Contains(rec.Approver, "delegated") {
		t.Fatalf("a delegation must never be recorded as a human approval: %+v", rec)
	}
}

func TestDelegatedRealCloudWithinGrant(t *testing.T) {
	t.Setenv(DelegatedEnv, envVal("shop", t0.Add(20*time.Hour), "round 2"))
	rec, ok, err := Delegated(Record{App: "shop"}, req(ActionApply, "staging", false, testGrant()))
	if !ok || err != nil {
		t.Fatalf("grant covers it: %v", err)
	}
	d := rec.Delegation
	if d.GrantID != "live-test-1" || d.Delegator != "engineer-a" || !d.ExpiresAt.Equal(testGrant().ExpiresAt) {
		t.Fatalf("delegation must name the grant, its delegator and the earlier expiry: %+v", d)
	}
	if IsHuman(rec) {
		t.Fatal("not a human approval")
	}
}

func TestValidateGrants(t *testing.T) {
	bad := []func(*Grant){
		func(g *Grant) { g.ID = "" },
		func(g *Grant) { g.Apps = nil },
		func(g *Grant) { g.Apps = []string{"*"} },
		func(g *Grant) { g.Environments = []string{"prod"} },
		func(g *Grant) { g.Environments = []string{"production"} },
		func(g *Grant) { g.Actions = []string{"terraform-apply-anything"} },
		func(g *Grant) { g.Delegator = "" },
		func(g *Grant) { g.Reason = "" },
		func(g *Grant) { g.ExpiresAt = time.Time{} },
		func(g *Grant) { g.ExpiresAt = g.GrantedAt.Add(-time.Minute) },
		func(g *Grant) { g.ExpiresAt = g.GrantedAt.Add(25 * time.Hour) },
	}
	for i, mut := range bad {
		g := testGrant()
		mut(&g)
		if err := ValidateGrants([]Grant{g}, nil); err == nil {
			t.Errorf("case %d: invalid grant accepted: %+v", i, g)
		}
	}
	if err := ValidateGrants([]Grant{testGrant()}, nil); err != nil {
		t.Fatal(err)
	}
	if err := ValidateGrants([]Grant{testGrant(), testGrant()}, nil); err == nil {
		t.Fatal("duplicate ids must be refused")
	}
}

func TestTierAllows(t *testing.T) {
	human := &Record{Method: MethodTerminal}
	deleg := &Record{Method: MethodDelegated, Delegation: &Delegation{}}
	auto := &Record{Method: MethodAutoRunbook, Delegation: &Delegation{}}
	var p *Policy
	for _, c := range []struct {
		risk string
		r    *Record
		ok   bool
	}{
		{"safe", human, true}, {"safe", deleg, true}, {"safe", auto, true},
		{"approval", human, true}, {"approval", deleg, true}, {"approval", auto, false},
		{"forbidden", human, false}, {"unknown-risk", human, false},
		{"approval", &Record{Method: "auto-fix"}, false},
	} {
		if err := p.TierAllows(c.risk, c.r); (err == nil) != c.ok {
			t.Errorf("risk %s method %s: ok=%v err=%v", c.risk, c.r.Method, c.ok, err)
		}
	}
}

// The shipped templates/approval-policy.yaml is the source of truth and equals DefaultPolicy.
func TestShippedPolicyEqualsDefault(t *testing.T) {
	_, file, _, _ := runtime.Caller(0)
	path := filepath.Join(filepath.Dir(file), "..", "..", "templates", "approval-policy.yaml")
	if _, err := os.Stat(path); err != nil {
		t.Fatalf("templates/approval-policy.yaml missing: %v", err)
	}
	p, err := LoadPolicy(path)
	if err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(p, DefaultPolicy()) {
		t.Fatalf("approval-policy.yaml differs from DefaultPolicy:\n%+v\n%+v", p, DefaultPolicy())
	}
	if err := DefaultPolicy().Validate(); err != nil {
		t.Fatal(err)
	}
}

func TestPolicyFloors(t *testing.T) {
	for i, mut := range []func(*Policy){
		func(p *Policy) { p.Delegation.ForbiddenEnvironments = []string{"production"} },
		func(p *Policy) { p.Delegation.MaxHours = 200 },
		func(p *Policy) { p.TypedYes.Word = "y" },
		func(p *Policy) { p.Tiers["forbidden"] = Tier{Approvals: []string{KindHuman}} },
		func(p *Policy) { p.Tiers["approval"] = Tier{Approvals: []string{KindAuto}} },
		func(p *Policy) { p.Delegation.RequireReason = false },
	} {
		p := DefaultPolicy()
		mut(&p)
		if p.Validate() == nil {
			t.Errorf("case %d: weakened policy accepted", i)
		}
	}
}

func TestActiveGrantRevocableByConfig(t *testing.T) {
	g := testGrant()
	if _, err := ActiveGrant([]Grant{g}, nil, ActionRunbook, "shop", "dev", t0); err != nil {
		t.Fatal(err)
	}
	g.Revoked = true
	if _, err := ActiveGrant([]Grant{g}, nil, ActionRunbook, "shop", "dev", t0); err == nil {
		t.Fatal("revoked grant must not match")
	}
	if _, err := ActiveGrant(nil, nil, ActionRunbook, "shop", "dev", t0); err == nil {
		t.Fatal("no grants: nothing is delegated")
	}
}
