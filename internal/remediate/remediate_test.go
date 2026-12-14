package remediate

import (
	"context"
	"encoding/json"
	"errors"
	"strings"
	"testing"

	"infra-pilot/internal/gates"
	"infra-pilot/internal/generate"
	"infra-pilot/internal/health"
	"infra-pilot/internal/llm"
)

// fakeLLM returns queued JSON responses and records every request.
type fakeLLM struct {
	responses []any
	requests  []llm.Request
}

func (f *fakeLLM) Name() string { return "fake" }
func (f *fakeLLM) Complete(_ context.Context, r llm.Request) (*llm.Response, error) {
	f.requests = append(f.requests, r)
	if len(f.responses) == 0 {
		return nil, errors.New("no more fake responses")
	}
	v := f.responses[0]
	f.responses = f.responses[1:]
	b, _ := json.Marshal(v)
	return &llm.Response{JSON: b, Provider: "fake"}, nil
}

const goodTF = `variable "images" {
  type    = map(string)
  default = {}
}
module "kms" {
  source = "MODULES/aws/kms"
  name   = "app"
}
module "db" {
  source      = "MODULES/aws/database"
  kms_key_arn = module.kms.key_arn
}
`

var lib = map[string][]string{"aws": {"kms", "database"}}

func blockedReport() *gates.Report {
	return &gates.Report{Blocked: true, Findings: []gates.Finding{
		{Tool: "conftest", ID: "IP-003", Title: "kms_key_arn is not set", Resource: "module.db", Blocking: true},
		{Tool: "checkov", ID: "CKV_AWS_157", Title: "Multi-AZ", Accepted: "dev tradeoff"},
		{Tool: "tflint", ID: "terraform_unused_declarations", Title: "unused variable"},
	}}
}

type counters struct{ install, restore, replan int }

func hooks(c *counters, replans []*gates.Report) Hooks {
	cur := goodTF
	return Hooks{
		Current: func() (string, error) { return cur, nil },
		Install: func(_ context.Context, tf string) ([]string, error) {
			c.install++
			if p := generate.GuardMain([]byte(tf), generate.GuardOptions{Library: lib}); len(p) > 0 {
				return p, nil
			}
			cur = tf
			return nil, nil
		},
		Restore: func(_ context.Context, tf string) error { c.restore++; cur = tf; return nil },
		Replan: func(context.Context) (*gates.Report, error) {
			i := c.replan
			c.replan++
			if i < len(replans) {
				return replans[i], nil
			}
			return blockedReport(), nil
		},
	}
}

func fix(tf string) map[string]any {
	return map[string]any{"main_tf": tf, "spec_changes_needed": false, "notes": []string{"fixed"}}
}

func TestPromptContainsOnlyBlockingFindings(t *testing.T) {
	f := &fakeLLM{responses: []any{fix(goodTF)}}
	c := &counters{}
	r := &Remediator{LLM: f, Max: 1, Hooks: hooks(c, []*gates.Report{{}})}
	if _, _, _, err := r.Gates(context.Background(), "sys", "app: x\n", blockedReport()); err != nil {
		t.Fatal(err)
	}
	p := f.requests[0].Prompt
	if !strings.Contains(p, "IP-003") {
		t.Error("blocking finding missing from prompt")
	}
	if strings.Contains(p, "CKV_AWS_157") || strings.Contains(p, "terraform_unused_declarations") {
		t.Error("accepted or advisory findings must not be sent for remediation")
	}
}

func TestResolvedStopsLoop(t *testing.T) {
	f := &fakeLLM{responses: []any{fix(goodTF), fix(goodTF)}}
	c := &counters{}
	r := &Remediator{LLM: f, Max: 2, Hooks: hooks(c, []*gates.Report{{Blocked: false}})}
	att, rep, _, err := r.Gates(context.Background(), "sys", "", blockedReport())
	if err != nil {
		t.Fatal(err)
	}
	if len(att) != 1 || att[0].Result != "resolved" || rep.Blocked || len(f.requests) != 1 {
		t.Fatalf("want 1 resolved attempt, got %+v", att)
	}
}

func TestAttemptsAreBounded(t *testing.T) {
	f := &fakeLLM{responses: []any{fix(goodTF), fix(goodTF), fix(goodTF), fix(goodTF)}}
	c := &counters{}
	r := &Remediator{LLM: f, Max: 2, Hooks: hooks(c, nil)} // every replan stays blocked
	att, rep, _, err := r.Gates(context.Background(), "sys", "", blockedReport())
	if err != nil {
		t.Fatal(err)
	}
	if len(att) != 2 || len(f.requests) != 2 || c.replan != 2 || !rep.Blocked {
		t.Fatalf("want exactly 2 attempts and still blocked; attempts=%d calls=%d", len(att), len(f.requests))
	}
}

func TestZeroAttemptsDisablesRemediation(t *testing.T) {
	f := &fakeLLM{}
	r := &Remediator{LLM: f, Max: 0, Hooks: hooks(&counters{}, nil)}
	att, _, _, _ := r.Gates(context.Background(), "sys", "", blockedReport())
	if len(att) != 0 || len(f.requests) != 0 {
		t.Fatal("max 0 must not call the AI")
	}
}

func TestGuardRejectionCountsAsFailedAttempt(t *testing.T) {
	bad := goodTF + "resource \"aws_s3_bucket\" \"x\" {\n  bucket = \"x\"\n}\n"
	f := &fakeLLM{responses: []any{fix(bad)}}
	c := &counters{}
	r := &Remediator{LLM: f, Max: 1, Hooks: hooks(c, nil)}
	att, rep, _, err := r.Gates(context.Background(), "sys", "", blockedReport())
	if err != nil {
		t.Fatal(err)
	}
	if len(att) != 1 || !strings.HasPrefix(att[0].Result, "rejected") {
		t.Fatalf("want rejected attempt, got %+v", att)
	}
	if c.replan != 0 || c.restore != 1 || !rep.Blocked {
		t.Errorf("rejected code must be restored and never planned: replan=%d restore=%d", c.replan, c.restore)
	}
}

func TestHardRulesRejectKMSRemoval(t *testing.T) {
	noKMS := strings.Replace(goodTF, "  kms_key_arn = module.kms.key_arn\n", "", 1)
	f := &fakeLLM{responses: []any{fix(noKMS)}}
	c := &counters{}
	r := &Remediator{LLM: f, Max: 1, Hooks: hooks(c, nil)}
	att, _, _, _ := r.Gates(context.Background(), "sys", "", blockedReport())
	if len(att) != 1 || !strings.Contains(att[0].Result, "kms_key_arn removed") || c.install != 0 {
		t.Fatalf("removing kms_key_arn must be rejected before install, got %+v install=%d", att, c.install)
	}
	if v := HardRules(goodTF, strings.Replace(goodTF, `module "kms" {`, `module "key" {`, 1)); len(v) == 0 {
		t.Error("removing module kms must be rejected")
	}
	if v := HardRules(goodTF, goodTF+"# see accepted_risks\n"); len(v) == 0 {
		t.Error("touching the risk register must be rejected")
	}
}

func TestRedact(t *testing.T) {
	// Fake credentials are assembled at runtime so repository secret scanners do not flag the test source.
	fakeKey := "AKIA" + strings.Repeat("Q", 16)
	fakeJWT := strings.Join([]string{"eyJhbGciOiJIUzI1NiJ9", "eyJzdWIiOiIxMjM0NTY3ODkwIn0", "dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"}, ".")
	in := `DB_PASSWORD=hunter2 api_key: "abc123" url=postgresql://app:s3cr3t@db.local:5432/x key ` + fakeKey + ` Authorization: Bearer abcdefghijklmnop token ` + fakeJWT + ` LOG_LEVEL=info`
	out := Redact(in)
	for _, leak := range []string{"hunter2", "abc123", "s3cr3t", fakeKey, "abcdefghijklmnop", "dozjgNryP4J3"} {
		if strings.Contains(out, leak) {
			t.Errorf("not redacted: %q in %s", leak, out)
		}
	}
	if !strings.Contains(out, "LOG_LEVEL=info") || !strings.Contains(out, "db.local:5432") {
		t.Errorf("non-secret context must survive: %s", out)
	}

	// JSON output (AWS CLI, kubectl), PEM blocks and well-known token formats (security review 2026-12-05).
	pem := "-----BEGIN " + "RSA PRIVATE KEY-----\nMIIEow" + strings.Repeat("A", 40) + "\n-----END RSA PRIVATE KEY-----"
	tokens := []string{"sk-ant-api03-" + strings.Repeat("x", 30), "gh" + "p_" + strings.Repeat("Z", 36), "k8s-aws-v1." + strings.Repeat("a", 40)}
	in = `{"SecretString": "pa55\"word", "db_password":"hunter3", "Name": "web", "secrets": [{"name": "DB"}]} ` + pem + " " + strings.Join(tokens, " ")
	out = Redact(in)
	for _, leak := range append([]string{"pa55", "hunter3", "MIIEow"}, tokens...) {
		if strings.Contains(out, leak) {
			t.Errorf("not redacted: %q in %s", leak, out)
		}
	}
	if !strings.Contains(out, `"Name": "web"`) || !strings.Contains(out, `"secrets": [{"name": "DB"}]`) {
		t.Errorf("non-secret JSON must survive: %s", out)
	}
}

func TestDiagnoseProposesPlanButNeverApplies(t *testing.T) {
	f := &fakeLLM{responses: []any{map[string]any{"root_cause": "wrong port", "fix_type": "terraform", "main_tf": goodTF, "notes": []string{"n"}}}}
	cur, plans := goodTF, 0
	d := &Diagnoser{LLM: f, Hooks: DiagnoseHooks{
		Current: func() (string, error) { return cur, nil },
		Collect: func(context.Context, string) (string, error) { return "event: task stopped\nDB_PASSWORD=hunter2", nil },
		Install: func(_ context.Context, tf string) ([]string, error) { cur = tf; return nil, nil },
		Restore: func(context.Context, string) error { return nil },
		NewPlan: func(context.Context) (string, error) { plans++; return "run-2", nil },
	}}
	checks := []health.Check{{Service: "frontend", OK: false, Running: "0/1"}, {Service: "cart", OK: true}}
	diag, _, err := d.Run(context.Background(), "app: x\n", checks)
	if err != nil {
		t.Fatal(err)
	}
	if diag.FixStatus != "proposed-plan" || diag.NewRunID != "run-2" || plans != 1 {
		t.Fatalf("want a new plan proposed, got %+v plans=%d", diag, plans)
	}
	if strings.Contains(f.requests[0].Prompt, "hunter2") {
		t.Error("evidence sent to the AI was not redacted")
	}
	if strings.Contains(f.requests[0].Prompt, "### cart") {
		t.Error("healthy services must not be included")
	}
}

func TestDiagnoseHealthyDoesNothing(t *testing.T) {
	f := &fakeLLM{}
	d := &Diagnoser{LLM: f, Hooks: DiagnoseHooks{Current: func() (string, error) { return goodTF, nil }}}
	diag, _, err := d.Run(context.Background(), "", []health.Check{{Service: "a", OK: true}})
	if err != nil || diag.FixStatus != "none" || len(f.requests) != 0 {
		t.Fatalf("healthy deployment must not call the AI: %+v %v", diag, err)
	}
}

// Review findings 2026-12-12: ECS name/value pairs, *_KEY names, and no over-redaction of
// harmless KEY-like names.
func TestRedactEnvPairsAndKeyNames(t *testing.T) {
	cases := map[string]string{
		`{"name":"DB_PASSWORD","value":"hunter2xyz"}`:                          "hunter2xyz",
		`{"name": "STRIPE_API_KEY", "value": "abc123def"}`:                     "abc123def",
		`{"value": "rev3rse0rder", "name": "SESSION_SECRET"}`:                  "rev3rse0rder",
		`{"name":"HOSTED_CREDENTIALS","value":"c0nfidential"}`:                 "c0nfidential",
		"LITELLM_MASTER_KEY=litellm-example-value":                             "litellm-example-value",
		"MASTER_KEY=supersecret1":                                              "supersecret1",
		"export KEY=plainkeyvalue":                                             "plainkeyvalue",
		`env: {MASTER_KEY: "quoted-value-1"}`:                                  "quoted-value-1",
		"master_key: sk-example-master-value":                                  "sk-example-master-value",
		`{"signingKey": "s1gn1ng-value"}`:                                      "s1gn1ng-value",
		"HOSTED_API_KEY=hosted-example":                                        "hosted-example",
		"{\n  \"name\": \"DB_PASSWORD\",\n  \"value\": \"multi-line-pass\"\n}": "multi-line-pass",
	}
	for in, secret := range cases {
		if out := Redact(in); strings.Contains(out, secret) {
			t.Errorf("not redacted: %q in %s", secret, out)
		}
	}
	// false positives: metrics, AWS tags, S3 keys, harmless env pairs and secret references stay readable
	for _, keep := range []string{
		"cache_key_count=42",
		"CACHE_KEY_COUNT=42",
		"KEYS_TOTAL=7",
		"partition_key_hits: 12",
		`{"Key": "Name", "Value": "web"}`,
		"Key: models/tuned.gguf",
		`{"name":"LLM_PRIMARY_ROUTE","value":"local"}`,
		`{"name":"LITELLM_CONFIG_SHA256","value":"9c41e07d"}`,
		`{"name":"DB_PASSWORD","valueFrom":"arn:aws:ssm:us-east-1:000000000000:parameter/shop/db"}`,
		`"KeyName": "ops-keypair"`,
	} {
		if out := Redact(keep); out != keep {
			t.Errorf("over-redacted: %q -> %q", keep, out)
		}
	}
}
