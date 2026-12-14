package pipeline

import (
	"bytes"
	"context"
	"errors"
	"os"
	"strings"
	"sync"
	"testing"
	"time"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/gates"
	"infra-pilot/internal/health"
	"infra-pilot/internal/report"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/term"
	"infra-pilot/internal/tf"
)

// recorder collects events; safe for the concurrent emits of generate and build.
type recorder struct {
	mu sync.Mutex
	ev []Event
}

func (r *recorder) add(e Event) { r.mu.Lock(); r.ev = append(r.ev, e); r.mu.Unlock() }
func (r *recorder) kinds() []string {
	r.mu.Lock()
	defer r.mu.Unlock()
	var out []string
	for _, e := range r.ev {
		out = append(out, string(e.Kind)+":"+e.Stage.Name)
	}
	return out
}

func TestStageEventsAndUnchangedCLIOutput(t *testing.T) {
	// Without hooks: the reference CLI output.
	plain := newTestP(t)
	var want bytes.Buffer
	plain.UI = &want
	r1, err := plain.newRun("dev", "deploy")
	if err != nil {
		t.Fatal(err)
	}
	r1.begin("plan")
	r1.end("plan", "ok", "+1 ~0 -/+0 -0")

	// With hooks: identical terminal text plus structured events.
	hooked := newTestP(t)
	var got bytes.Buffer
	hooked.UI = &got
	rec := &recorder{}
	hooked.Events = rec.add
	r2, err := hooked.newRun("dev", "deploy")
	if err != nil {
		t.Fatal(err)
	}
	r2.begin("plan")
	r2.end("plan", "ok", "+1 ~0 -/+0 -0")

	norm := func(s string) string { return strings.TrimRight(s, "0123456789ms\n ") }
	if norm(got.String()) != norm(want.String()) {
		t.Fatalf("the hook changed the CLI output:\nwant %q\ngot  %q", want.String(), got.String())
	}
	if k := strings.Join(rec.kinds(), ","); k != "run-started:,stage-begin:plan,stage-end:plan" {
		t.Fatalf("events = %s", k)
	}
	if rec.ev[0].RunID != r2.ID || rec.ev[0].RunKind != "deploy" || rec.ev[0].App != "shop" {
		t.Fatalf("run-started event incomplete: %+v", rec.ev[0])
	}
	if e := rec.ev[2]; e.Stage.Status != "ok" || e.Stage.Detail == "" {
		t.Fatalf("stage-end event incomplete: %+v", e)
	}
}

func TestLoadedRunGetsHooks(t *testing.T) {
	p := newTestP(t)
	rec := &recorder{}
	p.Events = rec.add
	r := &Run{ID: "x"} // as returned by LoadRun: no callbacks
	p.hooks(r)
	r.begin("apply")
	r.end("apply", "ok", "")
	if k := strings.Join(rec.kinds(), ","); k != "stage-begin:apply,stage-end:apply" {
		t.Fatalf("events = %s", k)
	}
}

func TestResultEndpoints(t *testing.T) {
	r := &Result{Health: []health.Check{
		{Service: "web", OK: true, URL: "http://a/"}, {Service: "route", OK: true, URL: "http://a/"},
		{Service: "api", OK: false, URL: "http://b/"}, {Service: "fn", OK: true, Skipped: true, URL: "http://c/"},
	}}
	if got := strings.Join(r.Endpoints(), " "); got != "http://a/" {
		t.Fatalf("endpoints = %q", got)
	}
}

// approvalFixture is a planned run ready for approval; ApplyHook records what was applied.
func approvalFixture(t *testing.T, blocked bool) (*P, *spec.Spec, *Run, *recorder, **approval.Record) {
	t.Helper()
	p := newTestP(t)
	p.Cfg.Targets.AWS.Emulator = true
	rec := &recorder{}
	p.Events = rec.add
	r, err := p.newRun("dev", "deploy")
	if err != nil {
		t.Fatal(err)
	}
	r.Fingerprint = "0123456789abcdef0123"
	r.Plan = &tf.Summary{Create: 3, Delete: 1, Risky: []tf.Change{{Address: "module.db.aws_db_instance.this", Actions: []string{"delete"}}}}
	r.Gates = &gates.Report{Blocked: blocked}
	r.Review = &report.Review{RiskLevel: "medium", Recommendation: "approve_with_caution"}
	s := &spec.Spec{App: "shop", Environment: "dev", Target: spec.Target{Cloud: "aws", Runtime: "serverless-container"}}
	var applied *approval.Record
	p.ApplyHook = func(_ context.Context, _ *spec.Spec, r *Run, a *approval.Record) error {
		applied = a
		r.Outcome = "deployed and healthy"
		r.Health = []health.Check{{Service: "web", OK: true, URL: "http://127.0.0.1:8080/"}}
		return nil
	}
	old := isTerminal
	isTerminal = func(*os.File) bool { return true }
	t.Cleanup(func() { isTerminal = old })
	t.Setenv(approval.DelegatedEnv, "")
	return p, s, r, rec, &applied
}

func TestApproveFuncApprovesAsTUI(t *testing.T) {
	p, s, r, rec, applied := approvalFixture(t, false)
	var seen ApprovalRequest
	p.ApproveFunc = func(_ context.Context, req ApprovalRequest) (bool, error) { seen = req; return true, nil }
	if err := p.Finish(context.Background(), s, r, nil); err != nil {
		t.Fatal(err)
	}
	if *applied == nil || (*applied).Method != approval.MethodTUI || (*applied).Approver == "" || (*applied).Fingerprint != r.Fingerprint {
		t.Fatalf("approval record wrong: %+v", *applied)
	}
	if !seen.HasPlan || seen.Plan.Create != 3 || seen.Plan.Delete != 1 || len(seen.Plan.Risky) != 1 || seen.Risk != "medium" ||
		seen.Recommend != "approve with caution" || seen.Verb != "apply" || !strings.HasSuffix(seen.ReviewPath, "review.html") || seen.Target != "aws / serverless-container (ECS Fargate)" {
		t.Fatalf("approval request incomplete: %+v", seen)
	}
	last := rec.ev[len(rec.ev)-1]
	if last.Kind != EventResult || last.Result.Outcome != "deployed and healthy" || len(last.Result.Endpoints()) != 1 || last.Result.Err != "" {
		t.Fatalf("result event wrong: %+v %+v", last, last.Result)
	}
}

func TestApproveFuncRejectAndErrorDoNotApply(t *testing.T) {
	for _, c := range []struct {
		name string
		fn   ApproveFunc
	}{
		{"rejected", func(context.Context, ApprovalRequest) (bool, error) { return false, nil }},
		{"ui error", func(context.Context, ApprovalRequest) (bool, error) { return true, errors.New("ui closed") }},
	} {
		p, s, r, _, applied := approvalFixture(t, false)
		p.ApproveFunc = c.fn
		err := p.Finish(context.Background(), s, r, nil)
		if err == nil || *applied != nil || !strings.HasPrefix(r.Outcome, "not approved") {
			t.Fatalf("%s: err=%v applied=%v outcome=%q", c.name, err, *applied, r.Outcome)
		}
	}
}

func TestBlockedPlanNeverReachesApproveFunc(t *testing.T) {
	p, s, r, _, applied := approvalFixture(t, true)
	asked := false
	p.ApproveFunc = func(context.Context, ApprovalRequest) (bool, error) { asked = true; return true, nil }
	err := p.Finish(context.Background(), s, r, nil)
	if !errors.Is(err, approval.ErrBlocked) || asked || *applied != nil {
		t.Fatalf("blocked: err=%v asked=%v applied=%v", err, asked, *applied)
	}
}

func TestDelegatedApprovalBypassesApproveFunc(t *testing.T) {
	p, s, r, _, applied := approvalFixture(t, false)
	t.Setenv(approval.DelegatedEnv, "shop|"+time.Now().Add(time.Hour).UTC().Format(time.RFC3339)+"|test authorisation")
	// Delegation needs a scoped, expiring grant on every target, an emulator included.
	p.Cfg.Approval.Delegations = []approval.Grant{{ID: "test-grant", Apps: []string{"shop"}, Environments: []string{"dev"},
		Actions: []string{approval.ActionApply}, Delegator: "engineer", Reason: "test",
		GrantedAt: time.Now().Add(-time.Hour), ExpiresAt: time.Now().Add(time.Hour)}}
	asked := false
	p.ApproveFunc = func(context.Context, ApprovalRequest) (bool, error) { asked = true; return false, nil }
	if err := p.Finish(context.Background(), s, r, nil); err != nil {
		t.Fatal(err)
	}
	if asked || *applied == nil || (*applied).Method != "delegated" {
		t.Fatalf("delegated: asked=%v applied=%+v", asked, *applied)
	}
}

func TestNoTerminalIsRefusedWithApproveFunc(t *testing.T) {
	p, s, r, _, applied := approvalFixture(t, false)
	isTerminal = func(*os.File) bool { return false }
	p.ApproveFunc = func(context.Context, ApprovalRequest) (bool, error) { return true, nil }
	if err := p.Finish(context.Background(), s, r, nil); !errors.Is(err, approval.ErrNoTTY) || *applied != nil {
		t.Fatalf("no terminal: err=%v applied=%v", err, *applied)
	}
}

func TestResultBox(t *testing.T) {
	healthy := []health.Check{
		{Service: "web", OK: true, URL: "https://shop.example/"},
		{Service: "web /api", OK: true, URL: "https://shop.example/api"},
		{Service: "worker", Skipped: true},
	}
	cases := []struct {
		name     string
		res      Result
		opt      BoxOptions
		want     []string
		unwanted []string
	}{
		{"deployed", Result{App: "shop", RunKind: "deploy", Outcome: "deployed and healthy", Health: healthy, Cost: "~$3.85/day · $117.07/month (built-in estimate)"},
			BoxOptions{Elapsed: 252 * time.Second, Log: "/x/last.log"},
			[]string{"✓ shop deployed and healthy", "Live      https://shop.example/", "          https://shop.example/api", "Checks    2/2 passed",
				"Time      4m12s", "Cost      ~$3.85/day · $117.07/month (built-in estimate) while running", "Remove    infra-pilot destroy shop"},
			[]string{"Details", "Next"}},
		{"deployed, cost unknown, real AWS", Result{App: "shop", RunKind: "deploy", Outcome: "deployed and healthy", Health: healthy[:1]},
			BoxOptions{Flags: " --aws"},
			[]string{"Checks    1/1 passed", "Remove    infra-pilot destroy shop --aws"}, []string{"Cost", "Time"}},
		{"destroyed", Result{App: "shop", RunKind: "destroy", Outcome: "destroyed", Cost: "stops ~$3.85/day · $117.07/month (built-in estimate)"}, BoxOptions{Elapsed: 61 * time.Second},
			[]string{"✓ shop destroyed", "Time      1m01s", "Saving    stops ~$3.85/day · $117.07/month (built-in estimate)", "Redeploy  infra-pilot deploy shop"}, []string{"Remove", "Live"}},
		{"up to date", Result{App: "shop", RunKind: "deploy", Outcome: OutcomeUpToDate, Live: []string{"https://shop.example/"}},
			BoxOptions{Elapsed: 40 * time.Second},
			[]string{"✓ shop already up to date — nothing to deploy", "Changes   none (infrastructure already matches; no approval needed)",
				"Live      https://shop.example/", "Remove    infra-pilot destroy shop"}, []string{"Checks", "Next"}},
		{"nothing to destroy", Result{App: "shop", RunKind: "destroy", Outcome: OutcomeNothingToDestroy}, BoxOptions{},
			[]string{"✓ shop: nothing to destroy", "Deploy    infra-pilot deploy shop"}, []string{"Remove", "Live", "Next"}},
		{"unhealthy", Result{App: "shop", RunKind: "deploy", Outcome: "deployed with unhealthy services", Failed: "verify: 1/2 healthy; unhealthy: api",
			Health: []health.Check{{Service: "web", OK: true, URL: "https://shop.example/"}, {Service: "api", Detail: "502"}}, Diagnosis: "/x/diagnosis.md", Err: "unhealthy"},
			BoxOptions{Log: "/x/last.log"},
			[]string{"✗ shop: deployed with unhealthy services", "Failed    verify: 1/2 healthy; unhealthy: api", "Checks    1/2 passed",
				"Diagnosis file:///x/diagnosis.md", "Details   file:///x/last.log", "Next      infra-pilot diagnose shop"}, []string{"Remove"}},
		{"plan failed", Result{App: "shop", RunKind: "deploy", Outcome: "plan failed: Error: invalid reference", Failed: "plan: Error: invalid reference", Err: "x"},
			BoxOptions{}, []string{"✗ shop: plan failed", "Failed    plan: Error: invalid reference", "Next      infra-pilot deploy shop"}, nil},
		{"blocked", Result{App: "shop", RunKind: "deploy", Outcome: "blocked", Failed: "gates: 2 blocking · 0 accepted · 0 advisory", Err: "blocked"},
			BoxOptions{}, []string{"✗ shop: blocked by the checks", "Next      infra-pilot show shop --open"}, nil},
		{"declined", Result{App: "shop", RunKind: "deploy", Outcome: "not approved: approval declined", Err: "not approved"},
			BoxOptions{}, []string{"– shop: not approved, nothing was changed", "Next      infra-pilot apply shop"}, []string{"Failed"}},
		{"destroy failed", Result{App: "shop", RunKind: "destroy", Outcome: "apply failed", Failed: "apply: timeout", Err: "x"},
			BoxOptions{}, []string{"✗ shop: apply failed", "Next      infra-pilot destroy shop"}, nil},
	}
	for _, c := range cases {
		box := ResultBox(&c.res, c.opt)
		for _, w := range c.want {
			if !strings.Contains(box, w) {
				t.Errorf("%s: missing %q in:\n%s", c.name, w, box)
			}
		}
		for _, u := range c.unwanted {
			if strings.Contains(box, u) {
				t.Errorf("%s: unexpected %q in:\n%s", c.name, u, box)
			}
		}
		if strings.Contains(box, "\x1b[") {
			t.Errorf("%s: no colour without Style.On", c.name)
		}
		c.opt.Style = term.Style{On: true}
		if coloured := ResultBox(&c.res, c.opt); term.Strip(coloured) != box {
			t.Errorf("%s: colour must not change the content", c.name)
		}
	}
}

func TestResultFromRun(t *testing.T) {
	p := newTestP(t)
	r := &Run{ID: "20260101T000000Z", Kind: "deploy", Outcome: "apply failed", Stages: []Stage{{Name: "plan", Status: "ok"}, {Name: "apply", Status: "failed", Detail: "Error: boom\nstack"}}}
	res := p.Result(r, nil)
	if res.App != "shop" || res.Failed != "apply: Error: boom" || res.Err != "" {
		t.Errorf("result = %+v", res)
	}
}
