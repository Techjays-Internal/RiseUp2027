package triage

import (
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"infra-pilot/internal/llm"
)

func TestReadOnlyAWS(t *testing.T) {
	allowed := []string{
		"ecs describe-services --cluster shop --services api",
		"ecs list-tasks --cluster shop --desired-status STOPPED",
		"logs filter-log-events --log-group-name /ecs/shop/api --filter-pattern ERROR",
		"logs tail /ecs/shop/api --since 10m",
		"cloudwatch get-metric-statistics --namespace AWS/ECS --metric-name MemoryUtilization",
		"elbv2 describe-target-health --target-group-arn arn:x",
		"lambda get-function-configuration --function-name f",
	}
	for _, c := range allowed {
		if err := ReadOnlyAWS(strings.Fields(c)); err != nil {
			t.Errorf("%q should be allowed: %v", c, err)
		}
	}
	denied := map[string]string{
		"ecs update-service --cluster shop --service api --desired-count 0": "not read-only",
		"ecs delete-service --cluster shop --service api":                   "not read-only",
		"secretsmanager get-secret-value --secret-id db":                    "not allowed",
		"ssm get-parameter --name x --with-decryption":                      "not allowed",
		"s3api get-object --bucket b --key k out":                           "not allowed",
		"dynamodb get-item --table-name t --key {}":                         "secret values, application data",
		"lambda get-function --function-name f":                             "secret values, application data",
		"ecr get-login-password":                                            "secret values, application data",
		"ecs describe-services --profile prod":                              "--profile",
		"ecs describe-services --endpoint-url=http://evil":                  "--endpoint-url",
		"ecs describe-services --region eu-west-1":                          "--region",
		"ecs describe-services --cli-input-json file:///etc/passwd":         "--cli-input-json",
		"logs filter-log-events --log-group-name fileb://x":                 "file://",
		"iam list-roles": "not allowed",
		"ecs":            "give a service and an operation",
	}
	for c, want := range denied {
		err := ReadOnlyAWS(strings.Fields(c))
		if err == nil || !strings.Contains(err.Error(), want) {
			t.Errorf("%q: want error containing %q, got %v", c, want, err)
		}
	}
}

func TestReadOnlyKubectl(t *testing.T) {
	allowed := []string{"get pods -o wide", "describe deployment/api", "logs deployment/api --tail=100 --previous",
		"get events --sort-by=.lastTimestamp", "rollout status deployment/api", "rollout history deployment/api", "top pods", "get configmaps"}
	for _, c := range allowed {
		if err := ReadOnlyKubectl(strings.Fields(c)); err != nil {
			t.Errorf("%q should be allowed: %v", c, err)
		}
	}
	denied := []string{"delete pod api-1", "exec api-1 -- sh", "scale deployment/api --replicas=0", "apply -f x.yaml",
		"edit deployment/api", "port-forward svc/api 8080", "rollout undo deployment/api", "rollout restart deployment/api",
		"get secrets", "get secret/db -o yaml", "describe secrets", "get pods,secrets", "get all", "get pods --kubeconfig /tmp/k",
		"get pods --context=prod", "get pods --as=admin", "get --raw /api/v1/namespaces/default/secrets", ""}
	for _, c := range denied {
		if err := ReadOnlyKubectl(strings.Fields(c)); err == nil {
			t.Errorf("%q must be denied", c)
		}
	}
}

// seqLLM answers investigation steps from a script, then the triage proposal.
type seqLLM struct {
	steps    []string
	proposal AIProposal
	reqs     []llm.Request
}

func (s *seqLLM) Name() string { return "seq" }
func (s *seqLLM) Complete(_ context.Context, r llm.Request) (*llm.Response, error) {
	s.reqs = append(s.reqs, r)
	if strings.Contains(string(r.Schema), `"findings"`) && len(s.steps) > 0 {
		a := s.steps[0]
		s.steps = s.steps[1:]
		return &llm.Response{JSON: json.RawMessage(a)}, nil
	}
	b, _ := json.Marshal(s.proposal)
	return &llm.Response{JSON: b}, nil
}

func TestTriageInvestigatesReadOnlyBeforeProposing(t *testing.T) {
	h := newHarness(t, "dev", rollback, true)
	ai := &seqLLM{proposal: rollback, steps: []string{
		`{"thought":"which revisions exist","action":"aws_read","args":[{"name":"command","value":"ecs list-task-definitions --family-prefix shop-api"}],"findings":""}`,
		`{"thought":"try to fix it directly","action":"aws_read","args":[{"name":"command","value":"ecs update-service --cluster shop --service api --desired-count 2"}],"findings":""}`,
		`{"thought":"compare with the spec","action":"service_spec","args":[{"name":"service","value":"api"}],"findings":""}`,
		`{"thought":"enough","action":"finish","args":[],"findings":"revision 7 sets a 6 MiB hard limit; revision 6 exists and deploy.yaml asks for 512 MiB"}`,
	}}
	h.tr.LLM = ai
	h.tr.InvestigateSteps = 10
	before := len(h.cli.mutations())
	res, err := h.tr.Run(context.Background())
	if err != nil {
		t.Fatalf("triage: %v", err)
	}
	inv := res.Investigation
	if inv == nil || inv.StoppedBy != "finish" || len(inv.Steps) != 4 || inv.ToolErrors != 1 {
		t.Fatalf("investigation = %+v", inv)
	}
	if !strings.Contains(inv.Steps[1].Error, "not read-only") {
		t.Fatalf("the write attempt must be refused by the guard: %q", inv.Steps[1].Error)
	}
	// The only mutation is the approved runbook (one update-service), never the AI's attempt.
	m := h.cli.mutations()[before:]
	if len(m) != 1 || strings.Contains(m[0], "--desired-count 2") {
		t.Fatalf("mutations = %v", m)
	}
	last := ai.reqs[len(ai.reqs)-1].Prompt
	if !strings.Contains(last, "Investigation (read-only tool calls by the AI)") || !strings.Contains(last, "6 MiB hard limit") {
		t.Fatal("the proposal must see the investigation findings")
	}
	if _, err := os.Stat(filepath.Join(res.Dir, "investigation.md")); err != nil {
		t.Fatal("investigation.md missing")
	}
	if !strings.Contains(inv.Steps[2].Result, "memory 512 MiB") {
		t.Fatalf("service_spec result: %q", inv.Steps[2].Result)
	}
}
