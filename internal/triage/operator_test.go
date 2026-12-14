package triage

import (
	"bytes"
	"context"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/health"
	"infra-pilot/internal/operator"
)

// Addresses from the documentation ranges (RFC 5737) only.
const (
	deployIP  = "198.51.100.23" // the operator's IP at deploy time (allowed)
	currentIP = "203.0.113.7"   // the operator's IP now (not allowed)
)

func blockedOperator() *operator.Access {
	a := operator.Check(context.Background(), []string{deployIP + "/32"}, "terraform output operator_cidrs",
		func(context.Context) (string, error) { return currentIP, nil })
	return &a
}

// gatewayChecks: the model service state and the gateway's URL check, which times out at the
// load balancer's security group.
func gatewayChecks(modelOK bool) []health.Check {
	model := health.Check{Service: "worker", Running: "0/1", Detail: "not running"}
	if modelOK {
		model = health.Check{Service: "worker", OK: true, Running: "1/1"}
	}
	return []health.Check{
		{Service: "api", Runtime: "serverless-container", Running: "1/1", URL: "http://alb.example/health",
			Detail: `Get "http://alb.example/health": context deadline exceeded (Client.Timeout exceeded while awaiting headers)`},
		{Service: "api", Runtime: "route", Running: "-", URL: "http://alb.example/", Detail: "unreachable: context deadline exceeded"},
		model,
	}
}

// Drill 1b (12 Dec): only the gateway checks fail, and only because the operator's IP changed.
// Triage must escalate at once: no AI call, no runbook, no hard stop.
func TestUnreachableFromOperatorEscalatesWithoutAction(t *testing.T) {
	h := newHarness(t, "dev", rollback, true)
	var ui bytes.Buffer
	h.tr.UI = &ui
	h.tr.Operator = blockedOperator()
	h.tr.Check = func(context.Context, time.Duration) []health.Check { return gatewayChecks(true) }
	res, err := h.tr.Run(context.Background())
	if !errors.Is(err, ErrEscalated) || res.Action != ActionEscalate || res.HardStop || h.approved != 0 || len(h.ai.reqs) != 0 || len(h.cli.mutations()) != 0 {
		t.Fatalf("must escalate without AI, approval or change: err=%v res=%+v ai=%d", err, res, len(h.ai.reqs))
	}
	for _, c := range res.Before[:2] {
		if !c.Unreachable || !strings.HasPrefix(c.Detail, UnreachableDetail) {
			t.Errorf("gateway check must be marked unreachable: %+v", c)
		}
	}
	if !strings.Contains(ui.String(), "checks will fail because your IP changed") || !strings.Contains(ui.String(), "redeploy or update operator_cidrs") {
		t.Errorf("the operator must be told clearly:\n%s", ui.String())
	}
	for _, f := range []string{"evidence.md", "handoff.md", "result.json"} {
		b, _ := os.ReadFile(filepath.Join(res.Dir, f))
		if strings.Contains(string(b), currentIP) || strings.Contains(string(b), deployIP) {
			t.Errorf("%s must not contain the operator's addresses:\n%s", f, b)
		}
		if f != "result.json" && !strings.Contains(string(b), "operator") {
			t.Errorf("%s must explain the operator access problem:\n%s", f, b)
		}
	}
	ev, _ := os.ReadFile(filepath.Join(res.Dir, "evidence.md"))
	if !strings.Contains(string(ev), "| UNREACHABLE | api |") {
		t.Errorf("evidence must mark the checks UNREACHABLE:\n%s", ev)
	}
}

// A real failure next to unreachable checks is still triaged; after the runbook every
// verifiable check passes, the gateway still cannot be reached from here: escalate, no hard stop.
func TestUnreachableChecksNeverCauseAHardStop(t *testing.T) {
	h := newHarness(t, "dev", AIProposal{RootCause: "worker scaled to 0", Evidence: []string{"desired 0"}, RunbookID: "ecs-scale-service",
		Params: []NV{{"service", "worker"}, {"count", "1"}}, ExpectedEffect: "worker 1/1", Confidence: "high"}, true)
	h.cli.rules = append([][2]string{{"describe-services", `{"services":[{"status":"ACTIVE","desiredCount":0,"runningCount":0,"taskDefinition":"arn:aws:ecs:r:000000000000:task-definition/shop-worker:3","deployments":[],"events":[]}]}`}}, h.cli.rules...)
	h.tr.Operator = blockedOperator()
	n := 0
	h.tr.Check = func(context.Context, time.Duration) []health.Check { n++; return gatewayChecks(n > 1) }
	res, err := h.tr.Run(context.Background())
	if !errors.Is(err, ErrEscalated) {
		t.Fatalf("err=%v outcome=%q", err, res.Outcome)
	}
	if res.HardStop || res.Healed || res.Approval == nil || res.Escalation == nil || !strings.Contains(res.Outcome, "no hard stop") {
		t.Fatalf("ran, not fully verified, escalated without hard stop: %+v", res)
	}
	if strings.Contains(strings.Join(failingServices(h.tr.Spec, res.Before), ","), "api") {
		t.Error("an unreachable check must not make its service a triage target")
	}
	hand, _ := os.ReadFile(res.Escalation.File)
	if !strings.Contains(string(hand), "not every check could be verified") || strings.Contains(string(hand), currentIP) {
		t.Errorf("handoff:\n%s", hand)
	}
}

func TestAllowedOperatorChangesNothing(t *testing.T) {
	a := operator.Check(context.Background(), []string{"203.0.113.0/24"}, "x", func(context.Context) (string, error) { return currentIP, nil })
	tr := &Triage{Operator: &a}
	checks := gatewayChecks(true)
	if got := tr.markUnreachable(checks); got != nil || checks[0].Unreachable {
		t.Fatalf("an allowed operator never marks checks: %v", got)
	}
	// A short running count is a real failure even with a URL.
	tr.Operator = blockedOperator()
	short := []health.Check{{Service: "api", Running: "0/1", URL: "http://alb.example/health", Detail: "timeout"}}
	if tr.markUnreachable(short); short[0].Unreachable {
		t.Fatal("0/1 running is a fault, not an access problem")
	}
}

func TestMaskPersonal(t *testing.T) {
	in := `{"userIdentity":{"type":"IAMUser","arn":"arn:aws:iam::111122223333:user/jane.doe@example.com","userName":"jane.doe@example.com"},` +
		`"eventName":"InvokeModel","eventSource":"bedrock.amazonaws.com","sourceIPAddress":"192.0.2.44","userAgent":"Boto3"}
INFO:     203.0.113.7:51234 - "POST /v1/chat/completions HTTP/1.1" 200
allowed 203.0.113.7/32, other host 203.0.113.70 stays; ecs caller "sourceIPAddress": "ecs.amazonaws.com"`
	got := MaskPersonal(in, []string{currentIP})
	for _, leak := range []string{"jane.doe", "example.com", "192.0.2.44", "203.0.113.7:", "203.0.113.7/"} {
		if strings.Contains(got, leak) {
			t.Errorf("leaks %q:\n%s", leak, got)
		}
	}
	for _, keep := range []string{"user/<redacted-email>", `"type":"IAMUser"`, "InvokeModel", "<operator-ip>:51234", "<operator-ip>/32",
		"203.0.113.70", `"sourceIPAddress":"<source-ip>"`, `"sourceIPAddress": "ecs.amazonaws.com"`, "bedrock.amazonaws.com"} {
		if !strings.Contains(got, keep) {
			t.Errorf("want %q (root cause must stay visible):\n%s", keep, got)
		}
	}
}

// Drill 2a (12 Dec): the evidence sent to the AI carried the operator IP and the IAM user's
// email. The prompt, evidence.md and handoff.md must not; the caller type must remain.
func TestPromptAndRecordsHaveNoEmailOrOperatorIP(t *testing.T) {
	h := newHarness(t, "dev", AIProposal{RootCause: "IAM user (human) called bedrock directly", Evidence: []string{"CloudTrail"}, RunbookID: None, Confidence: "medium"}, true)
	for i, r := range h.cli.rules {
		if r[0] == "logs tail" {
			h.cli.rules[i][1] = "INFO: " + currentIP + ":40312 - \"GET /health/liveliness\" 200\n" +
				"caller arn:aws:iam::111122223333:user/owner@example.org InvokeModel\n"
		}
	}
	h.tr.Operator = blockedOperator()
	res, err := h.tr.Run(context.Background())
	if !errors.Is(err, ErrEscalated) {
		t.Fatalf("err=%v", err)
	}
	texts := map[string]string{"prompt": h.ai.reqs[0].Prompt}
	for _, f := range []string{"evidence.md", "handoff.md", "result.json"} {
		b, _ := os.ReadFile(filepath.Join(res.Dir, f))
		texts[f] = string(b)
	}
	for name, s := range texts {
		for _, leak := range []string{currentIP, "owner@example.org"} {
			if strings.Contains(s, leak) {
				t.Errorf("%s leaks %q", name, leak)
			}
		}
	}
	if !strings.Contains(texts["prompt"], "user/<redacted-email>") || !strings.Contains(texts["prompt"], "<operator-ip>") {
		t.Errorf("the prompt must keep the caller type and say an address was masked:\n%s", texts["prompt"])
	}
}

// Drill 1b/2b (12 Dec): "Approved by delegation" was printed before "not approved". The
// decision is printed once, after the tier and hard-stop checks.
func TestRefusedDelegationIsNeverAnnouncedAsApproved(t *testing.T) {
	h := newHarness(t, "dev", rollback, false)
	if _, err := h.tr.Run(context.Background()); err == nil {
		t.Fatal("first run must hard-stop")
	}
	h2 := newHarness(t, "dev", rollback, true)
	h2.tr.RunsDir = h.tr.RunsDir
	h2.tr.Now = func() time.Time { return time.Now().Add(11 * time.Minute) }
	var ui bytes.Buffer
	h2.tr.UI = &ui
	h2.tr.Approve = func(_ context.Context, req Request) (*approval.Record, error) {
		rec := req.Base
		rec.Method, rec.Approver, rec.Reference = approval.MethodDelegated, "owner (delegated)", "grant g1"
		rec.Delegation = &approval.Delegation{Delegator: "owner"}
		return &rec, nil
	}
	if _, err := h2.tr.Run(context.Background()); err == nil {
		t.Fatal("a delegated approval after a hard stop must be refused")
	}
	out := ui.String()
	if strings.Contains(out, "Approved by") || strings.Contains(out, "Approved automatically") || !strings.Contains(out, "not approved") {
		t.Fatalf("a refusal must not be preceded by an approval line :\n%s", out)
	}

	// Accepted: the decision line comes after the summary, then the runbook runs.
	h3 := newHarness(t, "dev", rollback, true)
	var ui3 bytes.Buffer
	h3.tr.UI = &ui3
	if _, err := h3.tr.Run(context.Background()); err != nil {
		t.Fatal(err)
	}
	out = ui3.String()
	a, r := strings.Index(out, "Approved by tester (terminal)"), strings.Index(out, "Running ecs-rollback-task-definition")
	if a < 0 || r < a || strings.Count(out, "Approved by") != 1 {
		t.Fatalf("one decision line, before the run:\n%s", out)
	}
}

func TestSpendAlarmEvidenceExplainsAttributionLimit(t *testing.T) {
	th := 0.19
	sp := Alert{Name: "llm-gateway-demo-gateway-bedrock-spend", State: "ALARM", Service: "api", Metric: "Estimated Bedrock spend (USD per hour)",
		Namespace: "AWS/Bedrock", Threshold: &th, Comparison: "GreaterThanThreshold", Period: 300, EvaluationPeriods: 5}
	h := healthyHarness(t, AIProposal{RootCause: "direct calls", Evidence: []string{"CloudTrail"}, RunbookID: None, Confidence: "medium"})
	h.tr.Alerts = []Alert{sp}
	res, _ := h.tr.Run(context.Background())
	ev, _ := os.ReadFile(filepath.Join(res.Dir, "evidence.md"))
	if !strings.Contains(string(ev), "cannot tell callers apart") || !strings.Contains(h.ai.reqs[0].Prompt, "account-wide") {
		t.Fatalf("spend evidence must state the attribution limit:\n%s", ev)
	}
	if spendAlarm([]Alert{p95Alarm()}) {
		t.Fatal("p95 is not a spend alarm")
	}
}
