package pipeline

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/spec"
)

// TestAutoApproveSEC01 covers SEC-01: an automatic fix is approved only in dev, never for a
// Dockerfile fix, and never for a spec diff that changes image, command, env, exposure, files
// or ports.
func TestAutoApproveSEC01(t *testing.T) {
	baseSpec := func() *spec.Spec {
		return &spec.Spec{App: "shop", Environment: "dev", Target: spec.Target{Cloud: "aws", Runtime: "serverless-container"},
			Services: []spec.Service{{Name: "web", Image: "nginx:1", Port: 8080, HealthPath: "/", CPU: 256, Memory: 512, Replicas: 1,
				Env: []spec.EnvVar{{Name: "A", Value: "1"}}}}}
	}
	mutate := func(f func(*spec.Spec)) *spec.Spec { s := baseSpec(); f(s); return s }
	cases := []struct {
		name    string
		env     string
		fixType string
		after   *spec.Spec
		want    string // "" = auto-approved; else a substring of the reason
	}{
		{"prod refused", "prod", "terraform", nil, "only in dev"},
		{"staging refused", "staging", "terraform", nil, "only in dev"},
		{"empty environment refused", "", "terraform", nil, "only in dev"},
		{"dev terraform wiring allowed", "dev", "terraform", nil, ""},
		{"dev spec health path allowed", "dev", "spec", mutate(func(s *spec.Spec) { s.Services[0].HealthPath = "/health"; s.Services[0].Memory = 1024 }), ""},
		{"dev image change refused", "dev", "spec", mutate(func(s *spec.Spec) { s.Services[0].Image = "evil:latest" }), "web.image"},
		{"dev command change refused", "dev", "spec", mutate(func(s *spec.Spec) { s.Services[0].Command = []string{"sh", "-c", "x"} }), "web.command"},
		{"dev env change refused", "dev", "spec", mutate(func(s *spec.Spec) { s.Services[0].Env[0].Value = "2" }), "web.env"},
		{"dev public change refused", "dev", "spec", mutate(func(s *spec.Spec) { s.Services[0].Public = true }), "web.public"},
		{"dev port change refused", "dev", "spec", mutate(func(s *spec.Spec) { s.Services[0].Port = 80 }), "web.port"},
		{"dev files change refused", "dev", "spec", mutate(func(s *spec.Spec) { s.Services[0].Files = []spec.File{{Path: "/etc/x", Source: "x"}} }), "web.files"},
		{"dev added service refused", "dev", "spec", mutate(func(s *spec.Spec) { s.Services = append(s.Services, spec.Service{Name: "x", Image: "y"}) }), "adds service x"},
		{"dev Dockerfile fix refused", "dev", "dockerfile", nil, "Dockerfile fix"},
		{"unknown fix type refused", "dev", "", nil, "not eligible"},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			p, _ := actionP(t, true)
			r := &Run{ID: "20261214-000000", Environment: c.env}
			if err := os.MkdirAll(p.RunDir(r.ID), 0o700); err != nil {
				t.Fatal(err)
			}
			plan := wiringPlan
			if err := os.WriteFile(filepath.Join(p.RunDir(r.ID), "plan.json"), []byte(plan), 0o600); err != nil {
				t.Fatal(err)
			}
			human := approval.Record{Approver: "engineer", Method: "terminal"}
			p.Cfg.Approval.Delegations = []approval.Grant{autoFixGrant(time.Now())}
			p.Fix = &AutoFix{Round: 1, Max: 3, Base: &human, FixType: c.fixType}
			if c.fixType == "spec" {
				p.Fix.Before, p.Fix.After = baseSpec(), c.after
			}
			rec, why := p.autoApprove(r, approval.Record{RunID: r.ID, App: "shop", Environment: c.env}, false)
			if c.want == "" {
				if rec == nil || why != "" || rec.Method != "auto-fix" || rec.Delegation == nil || rec.Delegation.GrantID != "fix-test" || approval.IsHuman(rec) {
					t.Fatalf("want auto-approval within the grant, got %+v %q", rec, why)
				}
				return
			}
			if rec != nil || !strings.Contains(why, c.want) {
				t.Fatalf("want refusal containing %q, got %+v %q", c.want, rec, why)
			}
		})
	}
}

// autoFixGrant is an active grant for auto-fix of shop in dev.
func autoFixGrant(now time.Time) approval.Grant {
	return approval.Grant{ID: "fix-test", Apps: []string{"shop"}, Environments: []string{"dev"}, Actions: []string{approval.ActionAutoFix},
		Delegator: "engineer", Reason: "test", GrantedAt: now.Add(-time.Hour), ExpiresAt: now.Add(time.Hour)}
}

// autoFixP is a dev fix round whose plan is planJSON.
func autoFixP(t *testing.T, planJSON string) (*P, *Run) {
	t.Helper()
	p, _ := actionP(t, true)
	r := &Run{ID: "20261216-000000", Environment: "dev"}
	if err := os.MkdirAll(p.RunDir(r.ID), 0o700); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(p.RunDir(r.ID), "plan.json"), []byte(planJSON), 0o600); err != nil {
		t.Fatal(err)
	}
	human := approval.Record{Approver: "engineer", Method: "terminal"}
	p.Fix = &AutoFix{Round: 1, Max: 3, Base: &human, FixType: "terraform"}
	return p, r
}

const wiringPlan = `{"format_version":"1.2","resource_changes":[{"address":"module.app.aws_ecs_task_definition.this","mode":"managed","type":"aws_ecs_task_definition","change":{"actions":["delete","create"]}}]}`

// Review 16 Dec 2026: by default (no grant, as shipped) a fix round is never applied without the
// typed approval; a grant that is expired, revoked, for another app or for another action does
// not count either.
func TestAutoFixNeedsAnActiveGrant(t *testing.T) {
	now := time.Now()
	other := autoFixGrant(now)
	other.Apps = []string{"other"}
	expired := autoFixGrant(now)
	expired.GrantedAt, expired.ExpiresAt = now.Add(-3*time.Hour), now.Add(-time.Hour)
	revoked := autoFixGrant(now)
	revoked.Revoked = true
	runbookOnly := autoFixGrant(now)
	runbookOnly.Actions = []string{approval.ActionRunbook}
	for name, gs := range map[string][]approval.Grant{"none": nil, "other app": {other}, "expired": {expired}, "revoked": {revoked}, "other action": {runbookOnly}} {
		p, r := autoFixP(t, wiringPlan)
		p.Cfg.Approval.Delegations = gs
		rec, why := p.autoApprove(r, approval.Record{RunID: r.ID, App: "shop", Environment: "dev"}, false)
		if rec != nil || !strings.Contains(why, "auto-fix") {
			t.Errorf("%s: want the typed approval, got %+v %q", name, rec, why)
		}
	}
	p, r := autoFixP(t, wiringPlan)
	p.Cfg.Approval.Delegations = []approval.Grant{autoFixGrant(now)}
	if rec, why := p.autoApprove(r, approval.Record{RunID: r.ID, App: "shop", Environment: "dev"}, false); rec == nil || why != "" {
		t.Fatalf("an active auto-fix grant must allow a wiring-only fix: %q", why)
	}
}

// Review 16 Dec 2026: even within a grant, an automatic fix never creates, updates or deletes IAM
// resources, security-group ingress or listeners.
func TestAutoFixRefusesAccessChanges(t *testing.T) {
	for _, c := range []struct{ typ, action string }{
		{"aws_iam_policy", "create"}, {"aws_iam_role_policy", "update"}, {"aws_iam_role_policy_attachment", "create"},
		{"aws_iam_role", "update"}, {"aws_security_group", "update"}, {"aws_vpc_security_group_ingress_rule", "create"},
		{"aws_security_group_rule", "create"}, {"aws_lb_listener", "update"}, {"aws_lb_listener_rule", "create"},
		{"google_cloud_run_v2_service_iam_member", "create"}, {"google_project_iam_member", "create"}, {"google_compute_firewall", "update"},
	} {
		plan := `{"format_version":"1.2","resource_changes":[{"address":"x.` + c.typ + `.this","mode":"managed","type":"` + c.typ + `","change":{"actions":["` + c.action + `"]}}]}`
		p, r := autoFixP(t, plan)
		p.Cfg.Approval.Delegations = []approval.Grant{autoFixGrant(time.Now())}
		rec, why := p.autoApprove(r, approval.Record{RunID: r.ID, App: "shop", Environment: "dev"}, false)
		if rec != nil || !strings.Contains(why, "changes access") {
			t.Errorf("%s %s: want the typed approval, got %+v %q", c.action, c.typ, rec, why)
		}
	}
	// Wiring that is not access (an egress rule, a target group) is still eligible.
	plan := `{"format_version":"1.2","resource_changes":[{"address":"a","mode":"managed","type":"aws_vpc_security_group_egress_rule","change":{"actions":["create"]}},{"address":"b","mode":"managed","type":"aws_lb_target_group","change":{"actions":["update"]}}]}`
	p, r := autoFixP(t, plan)
	p.Cfg.Approval.Delegations = []approval.Grant{autoFixGrant(time.Now())}
	if rec, why := p.autoApprove(r, approval.Record{RunID: r.ID, App: "shop", Environment: "dev"}, false); rec == nil {
		t.Fatalf("egress rule and target group update must stay eligible: %q", why)
	}
}

func TestAutoApproveSpecFixWithoutBeforeIsRefused(t *testing.T) {
	if why := unsafeFixType(&AutoFix{FixType: "spec"}); why == "" {
		t.Fatal("a spec fix that cannot be compared must need a human")
	}
}
