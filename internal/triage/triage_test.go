package triage

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/execx"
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
	if err == nil || h.approved != 0 || len(h.cli.mutations()) != 0 || !strings.HasPrefix(res.Outcome, "no runbook proposed") {
		t.Fatalf("err=%v res=%+v", err, res)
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

func TestAutoApproval(t *testing.T) {
	restart := AIProposal{RootCause: "hung tasks", RunbookID: "ecs-restart-service", Params: []NV{{"service", "api"}}, Confidence: "medium"}
	cases := []struct {
		name      string
		env       string
		flag      bool
		p         AIProposal
		wantHuman bool
	}{
		{"safe runbook, dev, opted in", "dev", true, restart, false},
		{"safe runbook, dev, not opted in (default)", "dev", false, restart, true},
		{"safe runbook, staging, opted in", "staging", true, restart, true},
		{"approval runbook, dev, opted in", "dev", true, rollback, true},
	}
	for _, c := range cases {
		h := newHarness(t, c.env, c.p, true)
		h.tr.AutoApproveSafeInDev = c.flag
		res, err := h.tr.Run(context.Background())
		if err != nil {
			t.Errorf("%s: %v", c.name, err)
			continue
		}
		if (h.approved == 1) != c.wantHuman {
			t.Errorf("%s: human asked = %v, want %v", c.name, h.approved == 1, c.wantHuman)
		}
		if !c.wantHuman && (res.Approval.Method != approval.MethodAutoRunbook || res.Approval.Approver == "") {
			t.Errorf("%s: approval = %+v", c.name, res.Approval)
		}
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
