package triage

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/guardrails"
	"infra-pilot/internal/health"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/memory"
	"infra-pilot/internal/runbook"
	"infra-pilot/internal/spec"
)

// ---------------------------------------------------------------- fakes (no cloud, no AI)

type fakeCLI struct {
	mu    sync.Mutex
	calls []string
	rules [][2]string // contains => stdout
}

func (f *fakeCLI) run(_ context.Context, c execx.Cmd) (execx.Result, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	line := c.Name + " " + strings.Join(c.Args, " ")
	f.calls = append(f.calls, line)
	for _, r := range f.rules {
		if strings.Contains(line, r[0]) {
			return execx.Result{Stdout: r[1]}, nil
		}
	}
	return execx.Result{}, errors.New("not available in this test: " + c.Name)
}

func (f *fakeCLI) mutations() []string {
	var out []string
	for _, c := range f.calls {
		if strings.Contains(c, "update-service") || strings.Contains(c, "register-task-definition") || strings.Contains(c, "scale ") {
			out = append(out, c)
		}
	}
	return out
}

type fakeLLM struct {
	answer any
	reqs   []llm.Request
}

func (f *fakeLLM) Name() string { return "fake" }
func (f *fakeLLM) Complete(_ context.Context, r llm.Request) (*llm.Response, error) {
	f.reqs = append(f.reqs, r)
	b, _ := json.Marshal(f.answer)
	return &llm.Response{JSON: b, Provider: "fake"}, nil
}

const ecsSvc = `{"services":[{"status":"ACTIVE","desiredCount":1,"runningCount":0,"pendingCount":1,
"taskDefinition":"arn:aws:ecs:us-east-1:000000000000:task-definition/shop-api:7",
"deployments":[{"status":"PRIMARY","taskDefinition":"arn:aws:ecs:us-east-1:000000000000:task-definition/shop-api:7","desiredCount":1,"runningCount":0,"failedTasks":4,"rolloutState":"IN_PROGRESS"}],
"events":[{"createdAt":"2026-12-03T10:00:00Z","message":"(service api) has started 1 tasks"}]}]}`

func ecsCLI() *fakeCLI {
	return &fakeCLI{rules: [][2]string{
		{"describe-services", ecsSvc},
		{"describe-task-definition", `{"taskDefinition":{"cpu":"256","memory":"512","containerDefinitions":[{"name":"api","image":"img","memory":6}]}}`},
		{"list-tasks", `{"taskArns":["arn:t1"]}`},
		{"describe-tasks", `{"tasks":[{"taskDefinitionArn":"x/shop-api:7","stopCode":"EssentialContainerExited","stoppedReason":"Essential container in task exited","containers":[{"name":"api","exitCode":137,"reason":"OutOfMemoryError: Container killed due to memory usage"}]}]}`},
		{"list-task-definitions", `{"taskDefinitionArns":["arn:aws:ecs:r:a:task-definition/shop-api:7","arn:aws:ecs:r:a:task-definition/shop-api:6"]}`},
		{"logs tail", "2026-12-03 api starting\npassword=hunter2\n"},
		{"update-service", `"ok"`},
		{"wait services-stable", ""},
	}}
}

func testSpec(env string) *spec.Spec {
	return &spec.Spec{App: "shop", Environment: env, Target: spec.Target{Cloud: "aws", Runtime: "serverless-container"},
		Services: []spec.Service{{Name: "api", Port: 8080, Public: true, CPU: 256, Memory: 512, Replicas: 1}, {Name: "worker", CPU: 256, Memory: 512, Replicas: 1}}}
}

func loadCatalogue(t *testing.T) *runbook.Catalogue {
	t.Helper()
	c, err := runbook.Load(filepath.Join("..", "..", "runbooks"))
	if err != nil {
		t.Fatal(err)
	}
	return c
}

type harness struct {
	tr       *Triage
	cli      *fakeCLI
	ai       *fakeLLM
	approved int
	events   []memory.Event
	checks   int
}

// newHarness: checks fail before the runbook and pass after it (when healAfter is true).
func newHarness(t *testing.T, env string, answer AIProposal, healAfter bool) *harness {
	h := &harness{cli: ecsCLI(), ai: &fakeLLM{answer: answer}}
	failing := []health.Check{{Service: "api", Running: "0/1", Detail: "not running"}, {Service: "worker", OK: true, Running: "1/1"}}
	ok := []health.Check{{Service: "api", OK: true, Running: "1/1"}, {Service: "worker", OK: true, Running: "1/1"}}
	h.tr = &Triage{App: "shop", Spec: testSpec(env), Catalogue: loadCatalogue(t), LLM: h.ai,
		Exec:    &runbook.Exec{Run: h.cli.run, Region: "us-east-1", Cluster: "shop", App: "shop"},
		RunsDir: t.TempDir(), LastDeploy: "run 20261203T090000Z: deployed and healthy, approved by Neville (terminal) 1h ago",
		Check: func(context.Context, time.Duration) []health.Check {
			h.checks++
			if h.checks > 1 && healAfter {
				return ok
			}
			return failing
		},
		Approve: func(_ context.Context, req Request) (*approval.Record, error) {
			h.approved++
			rec := req.Base
			rec.Approver, rec.Method, rec.ApprovedAt = "tester", approval.MethodTerminal, time.Now()
			return &rec, nil
		},
		Record: func(_ context.Context, e memory.Event) { h.events = append(h.events, e) },
	}
	return h
}

var rollback = AIProposal{RootCause: "revision 7 limits the container to 6 MiB; tasks are OOM-killed", Evidence: []string{"exit 137 OutOfMemoryError"},
	RunbookID: "ecs-rollback-task-definition", Params: []NV{{"service", "api"}}, ExpectedEffect: "api runs revision 6 and passes its checks", Confidence: "high"}

func TestTriageHealsWithApprovedRunbook(t *testing.T) {
	h := newHarness(t, "dev", rollback, true)
	res, err := h.tr.Run(context.Background())
	if err != nil {
		t.Fatalf("triage: %v", err)
	}
	if !res.Healed || res.Outcome != "healed by ecs-rollback-task-definition" || h.approved != 1 || res.Approval.Method != approval.MethodTerminal {
		t.Fatalf("result = %+v (approved %d)", res, h.approved)
	}
	m := h.cli.mutations()
	if len(m) != 1 || !strings.Contains(m[0], "--task-definition arn:aws:ecs:r:a:task-definition/shop-api:6") {
		t.Fatalf("mutations = %v", m)
	}
	for _, f := range []string{"evidence.md", "proposal.json", "approval.json", "actions.log", "result.json"} {
		if _, err := os.Stat(filepath.Join(res.Dir, f)); err != nil {
			t.Errorf("%s missing", f)
		}
	}
	if !strings.HasPrefix(filepath.Base(res.Dir), "triage-") {
		t.Errorf("dir = %s", res.Dir)
	}
	ev, _ := os.ReadFile(filepath.Join(res.Dir, "evidence.md"))
	for _, want := range []string{"OutOfMemoryError", "exit 137", "hard memory limit 6 MiB", "Last deploy", "approved by Neville"} {
		if !strings.Contains(string(ev), want) {
			t.Errorf("evidence.md lacks %q", want)
		}
	}
	if strings.Contains(string(ev), "hunter2") || strings.Contains(h.ai.reqs[0].Prompt, "hunter2") {
		t.Error("secrets in logs must be redacted before they are written or sent to the AI")
	}
	log, _ := os.ReadFile(filepath.Join(res.Dir, "actions.log"))
	if !strings.Contains(string(log), "$ aws ecs update-service --cluster shop --service api --task-definition") {
		t.Errorf("actions.log does not record the command:\n%s", log)
	}
	// The AI may only choose among the runbooks valid for this app (ECS in dev) or none.
	schema := string(h.ai.reqs[0].Schema)
	if !strings.Contains(schema, `"ecs-rollback-task-definition"`) || strings.Contains(schema, "k8s-") || strings.Contains(schema, "lambda-") || !strings.Contains(schema, `"none"`) {
		t.Errorf("schema enum = %s", schema)
	}
	if len(h.events) != 1 || h.events[0].Kind != memory.KindTriage || h.events[0].Data["approval_method"] != "terminal" {
		t.Errorf("memory events = %+v", h.events)
	}
	var saved Result
	b, _ := os.ReadFile(filepath.Join(res.Dir, "result.json"))
	if json.Unmarshal(b, &saved) != nil || !saved.Healed || len(saved.Before) != 2 || len(saved.After) != 2 || len(saved.Steps) != 2 {
		t.Errorf("result.json = %s", b)
	}
}

// runbooks.execute_profile: evidence, investigation and the post-approval re-check read with the
// read profile; only the approved runbook's commands run with the execute profile.
func TestExecuteProfileOnlyForApprovedRunbook(t *testing.T) {
	h := newHarness(t, "dev", rollback, true)
	var mu sync.Mutex
	profiles := map[string][]string{} // profile -> commands
	h.tr.Exec.Env = []string{"AWS_REGION=us-east-1", "AWS_PROFILE=triage-read"}
	h.tr.Exec.ExecuteEnv = []string{"AWS_REGION=us-east-1", "AWS_PROFILE=triage-runbook"}
	h.tr.Exec.Run = func(ctx context.Context, c execx.Cmd) (execx.Result, error) {
		p := ""
		for _, kv := range c.Env {
			if v, ok := strings.CutPrefix(kv, "AWS_PROFILE="); ok {
				p = v
			}
		}
		mu.Lock()
		profiles[p] = append(profiles[p], c.Name+" "+strings.Join(c.Args, " "))
		mu.Unlock()
		return h.cli.run(ctx, c)
	}
	res, err := h.tr.Run(context.Background())
	if err != nil || !res.Healed {
		t.Fatalf("triage: %v %+v", err, res)
	}
	if len(profiles) != 2 || len(profiles["triage-read"]) == 0 || len(profiles["triage-runbook"]) == 0 {
		t.Fatalf("commands by profile = %v", profiles)
	}
	for _, c := range profiles["triage-read"] {
		if strings.Contains(c, "update-service") || strings.Contains(c, "register-task-definition") {
			t.Errorf("a change ran with the read profile: %s", c)
		}
	}
	var update bool
	for _, c := range profiles["triage-runbook"] {
		update = update || strings.Contains(c, "update-service")
	}
	if !update {
		t.Errorf("the approved rollback did not run with the execute profile: %v", profiles["triage-runbook"])
	}
	// Prepared for approval and prepared again after approval: both reads with the read profile.
	var lists int
	for _, c := range profiles["triage-read"] {
		if strings.Contains(c, "list-task-definitions") {
			lists++
		}
	}
	if lists < 2 {
		t.Errorf("prepare and the post-approval re-check must read with the read profile: %v", profiles["triage-read"])
	}
}

func TestPolicyRejectionNeverAsksOrActs(t *testing.T) {
	cases := map[string]AIProposal{
		"count above limit":      {RunbookID: "ecs-scale-service", Params: []NV{{"service", "api"}, {"count", "9"}}},
		"not in catalogue":       {RunbookID: "run-shell", Params: []NV{{"service", "api"}}},
		"wrong runtime runbook":  {RunbookID: "k8s-scale-deployment", Params: []NV{{"service", "api"}, {"replicas", "2"}}},
		"unknown service":        {RunbookID: "ecs-restart-service", Params: []NV{{"service", "db"}}},
		"duplicated parameter":   {RunbookID: "ecs-scale-service", Params: []NV{{"service", "api"}, {"count", "2"}, {"count", "3"}}},
		"unknown extra argument": {RunbookID: "ecs-restart-service", Params: []NV{{"service", "api"}, {"command", "rm -rf /"}}},
	}
	for name, p := range cases {
		h := newHarness(t, "dev", p, true)
		res, err := h.tr.Run(context.Background())
		var pe *runbook.PolicyError
		if !errors.As(err, &pe) || !strings.HasPrefix(res.Policy, "rejected") || h.approved != 0 || len(h.cli.mutations()) != 0 || res.Healed {
			t.Errorf("%s: err=%v policy=%q approved=%d mutations=%v", name, err, res.Policy, h.approved, h.cli.mutations())
		}
		if _, err := os.Stat(filepath.Join(res.Dir, "approval.json")); err == nil {
			t.Errorf("%s: no approval may be recorded for a rejected proposal", name)
		}
	}
}

func TestNoRunbookProposed(t *testing.T) {
	h := newHarness(t, "dev", AIProposal{RootCause: "application bug", RunbookID: "none", Reasoning: "stack trace in app code"}, true)
	res, err := h.tr.Run(context.Background())
	if !errors.Is(err, ErrEscalated) || h.approved != 0 || len(h.cli.mutations()) != 0 || !strings.HasPrefix(res.Outcome, "escalated: no approved runbook fits") ||
		res.Action != ActionEscalate || res.Escalation == nil || res.Healed {
		t.Fatalf("err=%v res=%+v", err, res)
	}
	hand, rerr := os.ReadFile(filepath.Join(res.Dir, "handoff.md"))
	if rerr != nil || !strings.Contains(string(hand), "nothing was changed") || !strings.Contains(string(hand), "application bug") ||
		!strings.Contains(string(hand), "stack trace in app code") || !strings.Contains(string(hand), "failing: api") {
		t.Fatalf("handoff.md = %s (%v)", hand, rerr)
	}
}

func TestHealthyAppIsNotTriaged(t *testing.T) {
	h := newHarness(t, "dev", rollback, true)
	h.checks = 1 // the first check already passes
	res, err := h.tr.Run(context.Background())
	if err != nil || !res.Healed || len(h.ai.reqs) != 0 || h.approved != 0 {
		t.Fatalf("err=%v res=%+v ai=%d", err, res, len(h.ai.reqs))
	}
}

func TestDeclinedApprovalChangesNothing(t *testing.T) {
	h := newHarness(t, "dev", rollback, true)
	h.tr.Approve = func(context.Context, Request) (*approval.Record, error) { return nil, approval.ErrDeclined }
	res, err := h.tr.Run(context.Background())
	if !errors.Is(err, approval.ErrDeclined) || len(h.cli.mutations()) != 0 || !strings.HasPrefix(res.Outcome, "not approved") {
		t.Fatalf("err=%v outcome=%q mutations=%v", err, res.Outcome, h.cli.mutations())
	}
}

func TestApprovalForOtherStepsIsRefused(t *testing.T) {
	h := newHarness(t, "dev", rollback, true)
	h.tr.Approve = func(_ context.Context, req Request) (*approval.Record, error) {
		rec := req.Base
		rec.Fingerprint = strings.Repeat("0", 64) // an approval of something else
		rec.Approver = "tester"
		return &rec, nil
	}
	if _, err := h.tr.Run(context.Background()); err == nil || len(h.cli.mutations()) != 0 {
		t.Fatalf("err=%v mutations=%v", err, h.cli.mutations())
	}
}

// Review finding 2026-12-12: approval.json is written only after approval.Verify accepts the
// record; a typed approval of other steps leaves no approval.json and runs nothing.
func TestApprovalVerifiedBeforeSaved(t *testing.T) {
	h := newHarness(t, "dev", rollback, true)
	h.tr.Approve = func(_ context.Context, req Request) (*approval.Record, error) {
		rec := req.Base
		rec.Fingerprint = strings.Repeat("0", 64) // an approval of something else
		rec.Approver, rec.Method, rec.ApprovedAt = "tester", approval.MethodTerminal, time.Now()
		return &rec, nil
	}
	res, err := h.tr.Run(context.Background())
	if err == nil || !strings.Contains(err.Error(), "changed after approval") {
		t.Fatalf("want a fingerprint refusal, got %v", err)
	}
	if len(h.cli.mutations()) != 0 {
		t.Fatalf("mutations = %v", h.cli.mutations())
	}
	if res == nil || res.Dir == "" {
		t.Fatal("result dir missing")
	}
	if _, statErr := os.Stat(filepath.Join(res.Dir, "approval.json")); !os.IsNotExist(statErr) {
		t.Fatalf("approval.json must not be written for an unverified approval (stat: %v)", statErr)
	}
	if res.Approval != nil || !strings.HasPrefix(res.Outcome, "not approved") {
		t.Fatalf("approval=%v outcome=%q", res.Approval, res.Outcome)
	}
}

func autoGrant(env string, expires time.Time) approval.Grant {
	return approval.Grant{ID: "auto-dev", Apps: []string{"shop"}, Environments: []string{env}, Actions: []string{approval.ActionAutoRunbook},
		Delegator: "engineer-a", Reason: "demo week", GrantedAt: expires.Add(-12 * time.Hour), ExpiresAt: expires}
}

func TestAutoApproval(t *testing.T) {
	restart := AIProposal{RootCause: "hung tasks", Evidence: []string{"tasks running, health checks failing"}, RunbookID: "ecs-restart-service", Params: []NV{{"service", "api"}}, Confidence: "medium"}
	live := autoGrant("dev", time.Now().Add(time.Hour))
	expired := autoGrant("dev", time.Now().Add(-time.Minute))
	revoked := live
	revoked.Revoked = true
	cases := []struct {
		name      string
		env       string
		flag      bool
		grants    []approval.Grant
		p         AIProposal
		wantHuman bool
	}{
		{"safe runbook, dev, opted in with an active grant", "dev", true, []approval.Grant{live}, restart, false},
		{"safe runbook, dev, flag without a grant", "dev", true, nil, restart, true},
		{"safe runbook, dev, expired grant", "dev", true, []approval.Grant{expired}, restart, true},
		{"safe runbook, dev, revoked grant", "dev", true, []approval.Grant{revoked}, restart, true},
		{"safe runbook, dev, grant but flag off (default)", "dev", false, []approval.Grant{live}, restart, true},
		{"safe runbook, staging, opted in", "staging", true, []approval.Grant{live}, restart, true},
		{"approval runbook, dev, opted in", "dev", true, []approval.Grant{live}, rollback, true},
	}
	for _, c := range cases {
		h := newHarness(t, c.env, c.p, true)
		h.tr.AutoApproveSafeInDev = c.flag
		h.tr.Grants = c.grants
		res, err := h.tr.Run(context.Background())
		if err != nil {
			t.Errorf("%s: %v", c.name, err)
			continue
		}
		if (h.approved == 1) != c.wantHuman {
			t.Errorf("%s: human asked = %v, want %v", c.name, h.approved == 1, c.wantHuman)
		}
		if !c.wantHuman {
			a := res.Approval
			if a.Method != approval.MethodAutoRunbook || a.Delegation == nil || a.Delegation.Delegator != "engineer-a" || approval.IsHuman(a) {
				t.Errorf("%s: auto approval must be recorded with its delegator, never as human: %+v", c.name, a)
			}
		}
	}
}

// With the shipped configuration (no grants, auto-approval off, no delegation variable) nothing
// is approved without a typed "yes": the only approver left is the human prompt.
func TestDefaultConfigNeedsTypedYes(t *testing.T) {
	t.Setenv(approval.DelegatedEnv, "")
	for _, p := range []AIProposal{rollback, {RootCause: "hung", Evidence: []string{"tasks running, health checks failing"}, RunbookID: "ecs-restart-service", Params: []NV{{"service", "api"}}, Confidence: "medium"}} {
		h := newHarness(t, "dev", p, true)
		h.tr.Approve = func(_ context.Context, req Request) (*approval.Record, error) {
			h.approved++
			return nil, approval.ErrNoTTY // no human at a terminal
		}
		res, err := h.tr.Run(context.Background())
		if err == nil || res.Approval != nil || len(h.cli.mutations()) != 0 || h.approved != 1 {
			t.Fatalf("%s: without a human nothing may run: err=%v approval=%+v mutations=%v", p.RunbookID, err, res.Approval, h.cli.mutations())
		}
	}
}

func TestTierRefusesWrongApproval(t *testing.T) {
	h := newHarness(t, "dev", rollback, true) // risk: approval
	h.tr.Approve = func(_ context.Context, req Request) (*approval.Record, error) {
		rec := req.Base
		rec.Method, rec.Approver = approval.MethodAutoRunbook, "x"
		return &rec, nil
	}
	if _, err := h.tr.Run(context.Background()); err == nil || len(h.cli.mutations()) != 0 {
		t.Fatalf("an automatic approval of a risk: approval runbook must be refused: %v %v", err, h.cli.mutations())
	}
}

func TestGuardrailsCooldownAndHardStop(t *testing.T) {
	// 1. A runbook that does not heal: hard stop.
	h := newHarness(t, "dev", rollback, false)
	res, err := h.tr.Run(context.Background())
	if err == nil || !res.HardStop || !strings.Contains(res.Outcome, "hard stop") {
		t.Fatalf("failed re-verify must hard-stop: %v %+v", err, res)
	}
	// 2. Immediately again: the cooldown refuses before asking anyone.
	runs := h.tr.RunsDir
	h2 := newHarness(t, "dev", rollback, true)
	h2.tr.RunsDir = runs
	h2.tr.Now = func() time.Time { return time.Now().Add(time.Second) }
	res, err = h2.tr.Run(context.Background())
	if err == nil || h2.approved != 0 || len(h2.cli.mutations()) != 0 || !strings.Contains(res.Policy, "cooldown") {
		t.Fatalf("cooldown must refuse: %v %+v", err, res)
	}
	// 3. After the cooldown, inside the hard-stop window: a delegated approval is refused.
	h3 := newHarness(t, "dev", rollback, true)
	h3.tr.RunsDir = runs
	h3.tr.Now = func() time.Time { return time.Now().Add(11 * time.Minute) }
	h3.tr.Approve = func(_ context.Context, req Request) (*approval.Record, error) {
		rec := req.Base
		rec.Method, rec.Delegation = approval.MethodDelegated, &approval.Delegation{Delegator: "x"}
		return &rec, nil
	}
	res, err = h3.tr.Run(context.Background())
	if err == nil || len(h3.cli.mutations()) != 0 || res.Guardrails == nil || !res.Guardrails.HumanOnly {
		t.Fatalf("after a hard stop only a human may approve: %v %+v", err, res)
	}
	// 4. A typed human approval is accepted.
	h4 := newHarness(t, "dev", rollback, true)
	h4.tr.RunsDir = runs
	h4.tr.Now = func() time.Time { return time.Now().Add(12 * time.Minute) }
	if _, err := h4.tr.Run(context.Background()); err != nil || h4.approved != 1 {
		t.Fatalf("human approval after a hard stop: %v", err)
	}
}

func TestGuardrailsBoundRefusesBeforeApproval(t *testing.T) {
	h := newHarness(t, "dev", AIProposal{RootCause: "load", RunbookID: "ecs-scale-service", Params: []NV{{"service", "api"}, {"count", "3"}}}, true)
	g := guardrails.Default()
	g.Actions["ecs.set_desired_count"] = guardrails.Action{Bounds: map[string]guardrails.Bound{"count": {Min: 1, Max: 2}}}
	h.tr.Guard = &g
	res, err := h.tr.Run(context.Background())
	if err == nil || h.approved != 0 || len(h.cli.mutations()) != 0 || !strings.Contains(res.Policy, "guardrails") {
		t.Fatalf("out-of-bound value must be refused by the guardrails: %v %+v", err, res)
	}
}

func TestStillUnhealthyIsReported(t *testing.T) {
	h := newHarness(t, "dev", rollback, false)
	res, err := h.tr.Run(context.Background())
	if err == nil || res.Healed || !strings.Contains(res.Outcome, "still unhealthy: api") || len(h.cli.mutations()) != 1 {
		t.Fatalf("err=%v res=%+v", err, res)
	}
}

func TestPrepareFailureStopsBeforeApproval(t *testing.T) {
	h := newHarness(t, "dev", rollback, true)
	h.cli.rules = append([][2]string{{"list-task-definitions", `{"taskDefinitionArns":[]}`}}, h.cli.rules...)
	res, err := h.tr.Run(context.Background())
	if err == nil || h.approved != 0 || !strings.HasPrefix(res.Outcome, "runbook cannot run") {
		t.Fatalf("err=%v res=%+v", err, res)
	}
}

func TestReadOnlyToolAllowlist(t *testing.T) {
	h := newHarness(t, "dev", rollback, true)
	all := map[string]bool{}
	for _, x := range h.tr.Tools() {
		all[x.Name()] = true
	}
	for _, x := range h.tr.allowedTools() {
		if !all[x.Name()] {
			t.Fatalf("unexpected tool %s", x.Name())
		}
	}
	if len(h.tr.allowedTools()) != len(all) {
		t.Fatalf("the default allowlist must keep every read-only tool: %d of %d", len(h.tr.allowedTools()), len(all))
	}
	for name := range all {
		if d := guardrails.Default(); !d.ReadOnlyTool(name) {
			t.Errorf("tool %s is not on guardrails read_only_tools", name)
		}
	}
	g := guardrails.Default()
	g.ReadOnlyTools = []string{"check_health"}
	h.tr.Guard = &g
	if got := h.tr.allowedTools(); len(got) != 1 || got[0].Name() != "check_health" {
		t.Fatalf("a tool off the allowlist must not be offered: %v", got)
	}
}

// PERF-01: two triages started in the same second never share a run directory.
func TestTriageRunsInTheSameSecondGetTheirOwnDirectory(t *testing.T) {
	at := time.Date(2026, 12, 14, 9, 0, 0, 0, time.UTC)
	h := newHarness(t, "dev", rollback, false)
	h.tr.Now = func() time.Time { return at }
	h2 := newHarness(t, "dev", rollback, false)
	h2.tr.RunsDir, h2.tr.Now = h.tr.RunsDir, h.tr.Now
	r1, _ := h.tr.Run(context.Background())
	r2, _ := h2.tr.Run(context.Background())
	if r1 == nil || r2 == nil || r1.ID != "triage-20261214T090000Z" || r2.ID != "triage-20261214T090000Z-2" || r1.Dir == r2.Dir {
		t.Fatalf("run IDs: %+v %+v", r1, r2)
	}
	for _, r := range []*Result{r1, r2} {
		if _, err := os.Stat(filepath.Join(r.Dir, "result.json")); err != nil {
			t.Fatalf("%s: %v", r.ID, err)
		}
	}
}

// SEC-17: model-written root cause and approval summary reach the terminal without control
// characters.
func TestModelTextIsPrintableBeforeApproval(t *testing.T) {
	h := newHarness(t, "dev", AIProposal{RootCause: "bad deploy\x1b[2J\x1b]0;pwned\x07", RunbookID: rollback.RunbookID, Params: rollback.Params,
		Confidence: "high", Evidence: []string{"5xx\x1b[1A"}}, true)
	var seen Request
	approve := h.tr.Approve
	h.tr.Approve = func(ctx context.Context, req Request) (*approval.Record, error) {
		seen = req
		return approve(ctx, req)
	}
	_, _ = h.tr.Run(context.Background())
	if seen.RootCause == "" || strings.ContainsRune(seen.RootCause, 0x1b) || strings.ContainsRune(seen.Summary, 0x1b) || strings.ContainsRune(seen.Summary, 0x07) {
		t.Fatalf("control characters reached the approver: %q / %q", seen.RootCause, seen.Summary)
	}
}

// Review finding 14 Dec 2026 (approval TOCTOU): after the approval, the runbook is prepared
// again against the live state; when the re-prepared steps differ from the approved ones (here a
// revision the rollback would have landed on was deregistered meanwhile, so the target moves
// from :6 to :5), nothing runs and the outcome says why.
func TestStateChangedAfterApprovalRunsNothing(t *testing.T) {
	h := newHarness(t, "dev", rollback, true)
	h.tr.Approve = func(_ context.Context, req Request) (*approval.Record, error) {
		h.approved++
		h.cli.mu.Lock()
		h.cli.rules = append([][2]string{{"list-task-definitions", `{"taskDefinitionArns":["arn:aws:ecs:r:a:task-definition/shop-api:7","arn:aws:ecs:r:a:task-definition/shop-api:5"]}`}}, h.cli.rules...)
		h.cli.mu.Unlock()
		rec := req.Base
		rec.Approver, rec.Method, rec.ApprovedAt = "tester", approval.MethodTerminal, time.Now()
		return &rec, nil
	}
	res, err := h.tr.Run(context.Background())
	if err == nil || h.approved != 1 || len(h.cli.mutations()) != 0 || res.Healed || res.HardStop {
		t.Fatalf("err=%v approved=%d mutations=%v healed=%v hard_stop=%v", err, h.approved, h.cli.mutations(), res.Healed, res.HardStop)
	}
	if !strings.Contains(res.Outcome, "changed since approval") || !strings.Contains(res.Outcome, "nothing was changed") {
		t.Fatalf("outcome = %q", res.Outcome)
	}
	for _, s := range res.Steps {
		if s.Status != "not-run" {
			t.Fatalf("no step may run: %+v", res.Steps)
		}
	}
	if len(res.Steps) != 2 || len(res.After) != 0 {
		t.Fatalf("steps=%+v after=%+v", res.Steps, res.After)
	}
}

// The same state before and after the approval: the re-prepare matches and the runbook runs.
func TestUnchangedStateAfterApprovalRuns(t *testing.T) {
	h := newHarness(t, "dev", rollback, true)
	res, err := h.tr.Run(context.Background())
	if err != nil || !res.Healed {
		t.Fatalf("err=%v res=%+v", err, res)
	}
	n := 0
	for _, c := range h.cli.calls {
		if strings.Contains(c, "list-task-definitions") {
			n++
		}
	}
	if n != 2 {
		t.Fatalf("the rollback must be prepared twice (before and after the approval), got %d", n)
	}
}

// Another triage of the same app executed a runbook while this one waited for its approval: the
// rate re-check under the per-app lock (stage 6c) sees it, nothing runs and the incident is
// escalated. Without a concurrent run the claim marks this run as executing before it acts.
func TestConcurrentExecutionAfterApprovalRunsNothing(t *testing.T) {
	h := newHarness(t, "dev", rollback, true)
	h.tr.Approve = func(_ context.Context, req Request) (*approval.Record, error) {
		h.approved++
		other := filepath.Join(h.tr.RunsDir, "triage-20000101T000000Z-other")
		if err := os.MkdirAll(other, 0o700); err != nil {
			t.Fatal(err)
		}
		now := time.Now().UTC()
		raw := fmt.Sprintf(`{"id":"triage-20000101T000000Z-other","started":%q,"finished":%q,"runbook":"ecs-restart-service","steps":[{"status":"ok"}]}`,
			now.Format(time.RFC3339Nano), now.Format(time.RFC3339Nano))
		if err := os.WriteFile(filepath.Join(other, "result.json"), []byte(raw), 0o600); err != nil {
			t.Fatal(err)
		}
		rec := req.Base
		rec.Approver, rec.Method, rec.ApprovedAt = "tester", approval.MethodTerminal, time.Now()
		return &rec, nil
	}
	res, err := h.tr.Run(context.Background())
	if err == nil || h.approved != 1 || len(h.cli.mutations()) != 0 || res.Healed {
		t.Fatalf("err=%v approved=%d mutations=%v healed=%v", err, h.approved, h.cli.mutations(), res.Healed)
	}
	if !strings.Contains(res.Outcome, "after approval") || !strings.Contains(res.Outcome, "nothing was changed") {
		t.Fatalf("outcome = %q", res.Outcome)
	}
	for _, s := range res.Steps {
		if s.Status != "not-run" {
			t.Fatalf("no step may run: %+v", res.Steps)
		}
	}
}
