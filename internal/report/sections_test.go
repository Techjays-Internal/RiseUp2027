package report

import (
	"strings"
	"testing"

	"infra-pilot/internal/config"
	"infra-pilot/internal/gates"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/tf"
)

func TestComputeVerdict(t *testing.T) {
	clean := &gates.Report{Tools: []gates.ToolResult{{Tool: "checkov", Status: "passed"}}}
	approve := &Review{Recommendation: "approve"}
	fill := []FillValue{{Name: "api-key"}}
	cases := []struct {
		name    string
		g       *gates.Report
		r       *Review
		fill    []FillValue
		want    string
		because string
	}{
		{"clean", clean, approve, nil, VerdictGo, ""},
		{"blocking finding", &gates.Report{Blocked: true, Findings: []gates.Finding{{ID: "IP-001", Blocking: true}}}, approve, nil, VerdictNoGo, "1 blocking finding"},
		{"failed control", &gates.Report{Tools: []gates.ToolResult{{Tool: "conftest", Status: "error"}}}, approve, nil, VerdictNoGo, "control conftest failed to run"},
		{"blocked without findings", &gates.Report{Blocked: true}, approve, nil, VerdictNoGo, "the gates blocked the plan"},
		{"AI do not approve", clean, &Review{Recommendation: "do_not_approve"}, nil, VerdictNoGo, "do not approve"},
		{"blocking beats everything", &gates.Report{Findings: []gates.Finding{{Blocking: true}, {Accepted: "r"}}}, &Review{Recommendation: "approve_with_caution"}, fill, VerdictNoGo, "blocking"},
		{"advisory", &gates.Report{Findings: []gates.Finding{{ID: "x"}, {ID: "y"}}}, approve, nil, VerdictConditions, "2 advisory findings"},
		{"accepted risk", &gates.Report{Findings: []gates.Finding{{ID: "x", Accepted: "dev only"}}}, approve, nil, VerdictConditions, "1 accepted risk"},
		{"values to fill", clean, approve, fill, VerdictConditions, "1 value to fill by hand"},
		{"AI caution", clean, &Review{Recommendation: "approve_with_caution"}, nil, VerdictConditions, "approve with caution"},
		{"controls did not run", nil, approve, nil, VerdictConditions, "did not run"},
		{"no AI review", clean, nil, nil, VerdictGo, ""},
	}
	for _, c := range cases {
		v := ComputeVerdict(c.g, c.r, c.fill)
		if v.Decision != c.want || !strings.Contains(v.Line(), c.because) {
			t.Errorf("%s: got %q, want %s containing %q", c.name, v.Line(), c.want, c.because)
		}
	}
	if (Verdict{Decision: VerdictGo}).Line() != "GO" {
		t.Error("GO line must have no reasons")
	}
}

func TestEnvDiffStagingVsDev(t *testing.T) {
	rows := EnvDiff("staging", config.BuiltinEnvironments["dev"], config.BuiltinEnvironments["staging"])
	got := map[string]EnvDiffRow{}
	for _, r := range rows {
		got[r.Setting] = r
		if r.Dev == r.Env || r.Why == "" {
			t.Errorf("row %+v: equal values or no reason", r)
		}
	}
	// Every staging requirement of the built-in profile shows up, with the rule enforcing it.
	for setting, rule := range map[string]string{
		"NAT gateways (vpc-network nat_gateway_per_az)":    "ENV-005",
		"Application replicas (ecs-service desired_count)": "ENV-004",
		"Task size floor (cpu / memory)":                   "ENV-008",
		"RDS Multi-AZ (rds-database multi_az)":             "ENV-001",
		"Deletion protection (RDS, ALB)":                   "ENV-002",
		"RDS backup retention":                             "ENV-003",
		"CloudWatch log retention":                         "ENV-006",
		"Public entry":                                     "ENV-007",
		"ECS service autoscaling":                          "ENV-009",
		"RDS storage autoscaling":                          "ENV-010",
	} {
		r, ok := got[setting]
		if !ok {
			t.Errorf("missing row %q", setting)
			continue
		}
		if !strings.HasPrefix(r.Why, rule) {
			t.Errorf("%s: why %q does not name %s", setting, r.Why, rule)
		}
	}
	if r := got["Application replicas (ecs-service desired_count)"]; r.Dev != "1 (any)" || r.Env != "at least 2" {
		t.Errorf("replicas row: %+v", r)
	}
	if r := got["ECS service autoscaling"]; r.Env != "2 to 4 tasks" {
		t.Errorf("autoscaling row: %+v", r)
	}
	if len(EnvDiff("dev", config.BuiltinEnvironments["dev"], config.BuiltinEnvironments["dev"])) != 0 {
		t.Error("dev vs dev must have no rows")
	}
	// A custom profile that differs in one setting gives exactly one row.
	custom := config.Environment{LogRetentionDays: 30}
	if rows := EnvDiff("qa", config.Environment{}, custom); len(rows) != 1 || rows[0].Env != "at least 30 days" {
		t.Errorf("custom profile rows: %+v", rows)
	}
}

func reviewSpec(env string) *spec.Spec {
	return &spec.Spec{App: "shop", Environment: env, Target: spec.Target{Cloud: "aws", Runtime: "serverless-container"},
		Secrets: []spec.Secret{{Name: "session-key", Length: 32}},
		Services: []spec.Service{{Name: "web", Build: &spec.Build{Context: "."}, SecretEnv: []spec.EnvVar{
			{Name: "SESSION_KEY", Value: "secret:session-key"},
			{Name: "PAYMENT_API_KEY", Value: "secret:payment-api-key"},
			{Name: "DATABASE_URL", Value: "datastore:db.url"},
		}}},
		Notes: []string{
			"Port 8080 comes from app.js:131 (PORT), see also app.js:131 and src/server/main.go:12.",
			"OPENSHIFT_NODEJS_IP is not set: I assume the app binds to all interfaces.",
			"Gunicorn binds 0.0.0.0:8000 by default.",
		}}
}

func TestValuesToFillNamesOnly(t *testing.T) {
	fill := ValuesToFill(reviewSpec("staging"), nil)
	if len(fill) != 1 || fill[0].Name != "payment-api-key" {
		t.Fatalf("fill: %+v (generated secrets and datastore references need no value)", fill)
	}
	f := fill[0]
	if f.Secret != "shop/staging/payment-api-key" || !strings.Contains(f.Command, "aws secretsmanager put-secret-value --secret-id shop/staging/payment-api-key") ||
		!strings.Contains(f.Command, "read -rs VALUE") || !strings.Contains(f.Command, "unset VALUE") {
		t.Errorf("command: %q", f.Command)
	}
	if g := FillCommand("gcp", SecretID("gcp", "shop", "dev", "k")); !strings.Contains(g, "gcloud secrets versions add shop-dev-k --data-file=-") {
		t.Errorf("gcp command: %q", g)
	}
	// Caller-provided values come first and are not duplicated.
	extra := []FillValue{{Name: "payment-api-key", Command: "x"}, {Name: "oauth-client-secret", Command: "y"}}
	if got := ValuesToFill(reviewSpec("dev"), extra); len(got) != 2 || got[0].Command != "x" {
		t.Errorf("extra: %+v", got)
	}
}

func TestRepoEvidenceAndAssumptions(t *testing.T) {
	s := reviewSpec("dev")
	ev := RepoEvidence(s)
	if len(ev) != 1 || strings.Join(ev[0].Citations, ",") != "app.js:131,src/server/main.go:12" {
		t.Fatalf("evidence: %+v (IP:port must not count, duplicates dropped)", ev)
	}
	if a := Assumptions(s); len(a) != 1 || !strings.Contains(a[0], "I assume") {
		t.Errorf("assumptions: %+v", a)
	}
	nm := strings.Join(NotManaged(s, ValuesToFill(s, nil)), "\n")
	for _, want := range []string{"Container images for web", "state bucket", "Filling 1 secret value"} {
		if !strings.Contains(nm, want) {
			t.Errorf("not managed lacks %q:\n%s", want, nm)
		}
	}
}

func TestReviewMarkdownSections(t *testing.T) {
	g := &gates.Report{Tools: []gates.ToolResult{{Tool: "conftest", Status: "passed"}}, Findings: []gates.Finding{{Tool: "checkov", ID: "CKV_1", Accepted: "staging: no domain"}}}
	r := &Review{RiskLevel: "low", Recommendation: "approve", Summary: "s", Rationale: "r"}
	md := ReviewMarkdown("shop-staging", "staging", "run1", reviewSpec("staging"), &tf.Summary{}, g, r, "fp", ReviewContext{})
	for _, want := range []string{
		"**Verdict: GO WITH CONDITIONS: 1 accepted risk (risk register); 1 value to fill by hand**",
		"## How this environment differs from dev", "| Setting | dev | staging | Why (enforced by) |", "ENV-005",
		"## Values to fill", "`payment-api-key`", "put-secret-value --secret-id shop/staging/payment-api-key",
		"Generated by Terraform", "`session-key`",
		"## Repo evidence", "`app.js:131`, `src/server/main.go:12`",
		"## Not managed by Terraform", "## Assumptions",
	} {
		if !strings.Contains(md, want) {
			t.Errorf("review.md lacks %q:\n%s", want, md)
		}
	}
	// The review never contains a secret value, only names and commands.
	if !strings.Contains(md, "--secret-string \"$VALUE\"") {
		t.Error("fill command must read the value from the terminal variable")
	}

	// dev: no diff table; a custom staging profile from the configuration is used when given.
	dev := ReviewMarkdown("shop", "dev", "run1", reviewSpec("dev"), &tf.Summary{}, g, r, "fp", ReviewContext{})
	if strings.Contains(dev, "differs from dev") {
		t.Error("dev review must not show the diff table")
	}
	custom := config.Environment{MinReplicas: 3}
	md = ReviewMarkdown("shop-staging", "staging", "run1", reviewSpec("staging"), &tf.Summary{}, g, r, "fp", ReviewContext{Env: &custom})
	if !strings.Contains(md, "at least 3") || strings.Contains(md, "ENV-005") {
		t.Errorf("custom profile not used:\n%s", md)
	}
}

func TestHTMLAndTextShowVerdictAndSections(t *testing.T) {
	in := input()
	in.Environment = "staging"
	in.Spec = reviewSpec("staging")
	b, err := HTML(in)
	if err != nil {
		t.Fatal(err)
	}
	h := string(b)
	for _, want := range []string{`id="verdict"`, "NO-GO", `id="readiness"`, `id="env-diff"`, "ENV-007", `id="fill"`, "payment-api-key",
		`id="evidence"`, `id="not-managed"`, `id="assumptions"`, `href="#readiness"`} {
		if !strings.Contains(h, want) {
			t.Errorf("HTML lacks %q", want)
		}
	}
	txt, err := Text(in, "summary")
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(txt, "Verdict: NO-GO: 1 blocking finding") || !strings.Contains(txt, "payment-api-key") || !strings.Contains(txt, "Differs from dev") {
		t.Errorf("text summary:\n%s", txt)
	}
}
