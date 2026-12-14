package gates

import (
	"os"
	"path/filepath"
	"strings"
	"testing"

	"infra-pilot/internal/config"
)

// Fixtures in testdata/ are trimmed outputs of the real tools run on the
// microservices-demo plan and the scanner-benchmark insecure fixture (secrets redacted).

func fixture(t *testing.T, name string) []byte {
	t.Helper()
	b, err := os.ReadFile(filepath.Join("testdata", name))
	if err != nil {
		t.Fatal(err)
	}
	return b
}

func byID(fs []Finding) map[string]Finding {
	m := map[string]Finding{}
	for _, f := range fs {
		m[f.ID] = f
	}
	return m
}

func TestParseTFLint(t *testing.T) {
	fs, err := parseTFLint(fixture(t, "tflint.json"))
	if err != nil {
		t.Fatal(err)
	}
	m := byID(fs)
	if w := m["terraform_unused_declarations"]; w.Blocking || w.Severity != "warning" || !strings.HasPrefix(w.Resource, "main.tf:") {
		t.Errorf("warning must be advisory with a file:line resource, got %+v", w)
	}
	if e := m["aws_instance_invalid_type"]; !e.Blocking || e.Resource != "main.tf:42" {
		t.Errorf("error-severity rule must block, got %+v", e)
	}
}

func TestParseTFLintToolError(t *testing.T) {
	if _, err := parseTFLint(fixture(t, "tflint-error.json")); err == nil {
		t.Fatal("tflint configuration errors must surface as an error (gate fails closed)")
	}
	if _, err := parseTFLint([]byte("not json")); err == nil {
		t.Fatal("unparseable output must be an error")
	}
}

func TestParseCheckovObjectAndArray(t *testing.T) {
	obj, err := parseCheckov(fixture(t, "checkov.json"))
	if err != nil {
		t.Fatal(err)
	}
	arr, err := parseCheckov(fixture(t, "checkov-array.json"))
	if err != nil {
		t.Fatal(err)
	}
	if len(obj) == 0 || len(obj) != len(arr) {
		t.Fatalf("object form %d findings, array form %d: both must parse the same checks", len(obj), len(arr))
	}
	for _, f := range obj {
		if !f.Blocking || f.Tool != "checkov" || !strings.HasPrefix(f.ID, "CKV") || f.Resource == "" {
			t.Errorf("every failed check must block with an ID and resource, got %+v", f)
		}
	}
	if _, ok := byID(obj)["CKV_AWS_336"]; !ok {
		t.Error("expected CKV_AWS_336 from the fixture")
	}
}

func TestParseCheckovEmpty(t *testing.T) {
	for _, in := range []string{"", "  \n", `{"results":{"failed_checks":[]}}`, `[]`} {
		fs, err := parseCheckov([]byte(in))
		if err != nil || len(fs) != 0 {
			t.Errorf("input %q: got %v, %v; want no findings", in, fs, err)
		}
	}
}

func TestParseTrivyBlocksOnlyConfiguredSeverities(t *testing.T) {
	fs, err := parseTrivy(fixture(t, "trivy.json"), []string{"CRITICAL", "HIGH"})
	if err != nil {
		t.Fatal(err)
	}
	m := byID(fs)
	if _, ok := m["AWS-0001"]; ok {
		t.Error("PASS results must be ignored")
	}
	cases := map[string]bool{"AWS-0104": true, "AWS-0051": true, "AWS-0178": false, "AWS-0017": false}
	for id, block := range cases {
		f, ok := m[id]
		if !ok {
			t.Errorf("%s missing", id)
			continue
		}
		if f.Blocking != block {
			t.Errorf("%s (%s): blocking=%v want %v", id, f.Severity, f.Blocking, block)
		}
	}
	strict, _ := parseTrivy(fixture(t, "trivy.json"), []string{"CRITICAL"})
	if byID(strict)["AWS-0051"].Blocking {
		t.Error("HIGH must not block when only CRITICAL is configured")
	}
	if fs, err := parseTrivy(nil, nil); err != nil || len(fs) != 0 {
		t.Errorf("empty output: %v %v", fs, err)
	}
}

func TestParseGitleaks(t *testing.T) {
	fs, err := parseGitleaks(fixture(t, "gitleaks.json"))
	if err != nil {
		t.Fatal(err)
	}
	if len(fs) != 3 {
		t.Fatalf("got %d leaks, want 3", len(fs))
	}
	for _, f := range fs {
		if !f.Blocking || f.Severity != "CRITICAL" || !strings.HasPrefix(f.Resource, "main.tf:") {
			t.Errorf("leak must block with file:line, got %+v", f)
		}
	}
	if fs, err := parseGitleaks([]byte("")); err != nil || len(fs) != 0 {
		t.Errorf("empty report: %v %v", fs, err)
	}
	if fs, err := parseGitleaks([]byte("[]")); err != nil || len(fs) != 0 {
		t.Errorf("no leaks: %v %v", fs, err)
	}
}

func TestParseConftest(t *testing.T) {
	fs, err := parseConftest(fixture(t, "conftest-fail.json"))
	if err != nil {
		t.Fatal(err)
	}
	m := byID(fs)
	if f := m["IP-001"]; !f.Blocking || !strings.Contains(f.Title, "privileged") {
		t.Errorf("deny must block, got %+v", f)
	}
	if w := m["IP-007"]; w.Blocking || w.Severity != "MEDIUM" {
		t.Errorf("warn must be advisory, got %+v", w)
	}
	pass, err := parseConftest(fixture(t, "conftest-pass.json"))
	if err != nil || len(pass) != 0 {
		t.Errorf("passing plan: %v %v", pass, err)
	}
}

func TestSplitPolicyMsg(t *testing.T) {
	if id, rest := splitPolicyMsg("IP-003 module.db: kms"); id != "IP-003" || rest != "module.db: kms" {
		t.Errorf("got %q %q", id, rest)
	}
	if id, _ := splitPolicyMsg("nospace"); id != "POLICY" {
		t.Errorf("message without an ID must map to POLICY, got %q", id)
	}
}

func testConfig() *config.Config {
	return &config.Config{AcceptedRisks: []config.AcceptedRisk{
		{IDs: []string{"CKV_AWS_336", "GATE-ERROR"}, Environments: []string{"dev"}, Reason: "dev only"},
		{IDs: []string{"AWS-0178"}, Environments: []string{"dev", "prod"}, Reason: "false positive"},
	}}
}

func findings() []Finding {
	return []Finding{
		{Tool: "trivy", ID: "AWS-0178", Blocking: false, Severity: "MEDIUM"},
		{Tool: "checkov", ID: "CKV_AWS_336", Blocking: true, Resource: "b"},
		{Tool: "checkov", ID: "CKV_AWS_999", Blocking: true, Resource: "a"},
		{Tool: "tflint", ID: "GATE-ERROR", Blocking: true},
		{Tool: "conftest", ID: "IP-007", Blocking: false},
	}
}

func TestFinaliseAppliesRegisterForEnvironmentOnly(t *testing.T) {
	dev := &Report{Environment: "dev", Findings: findings()}
	finalise(dev, testConfig())
	d := byID(dev.Findings)
	if f := d["CKV_AWS_336"]; f.Blocking || f.Accepted != "dev only" {
		t.Errorf("dev: CKV_AWS_336 must be accepted, got %+v", f)
	}
	if f := d["AWS-0178"]; f.Accepted != "false positive" {
		t.Errorf("dev: AWS-0178 must carry its reason, got %+v", f)
	}

	prod := &Report{Environment: "prod", Findings: findings()}
	finalise(prod, testConfig())
	p := byID(prod.Findings)
	if f := p["CKV_AWS_336"]; !f.Blocking || f.Accepted != "" {
		t.Errorf("prod: a dev-only acceptance must not apply, got %+v", f)
	}
}

func TestFinaliseNeverAcceptsGateErrors(t *testing.T) {
	r := &Report{Environment: "dev", Findings: findings()}
	finalise(r, testConfig())
	if f := byID(r.Findings)["GATE-ERROR"]; !f.Blocking || f.Accepted != "" {
		t.Errorf("a control that failed to run must always block, even if listed in the register: %+v", f)
	}
	if !r.Blocked {
		t.Error("report must be blocked")
	}
}

func TestFinaliseBlockedFlagAndOrdering(t *testing.T) {
	clean := &Report{Environment: "dev", Findings: []Finding{
		{Tool: "checkov", ID: "CKV_AWS_336", Blocking: true},
		{Tool: "conftest", ID: "IP-007"},
	}, Blocked: true}
	finalise(clean, testConfig())
	if clean.Blocked {
		t.Error("all blocking findings accepted: report must not be blocked")
	}

	r := &Report{Environment: "dev", Findings: findings(), Tools: []ToolResult{{Tool: "trivy"}, {Tool: "checkov"}, {Tool: "gitleaks"}}}
	finalise(r, testConfig())
	seenAdvisory := false
	for _, f := range r.Findings {
		if !f.Blocking {
			seenAdvisory = true
		} else if seenAdvisory {
			t.Fatalf("blocking findings must sort first: %+v", r.Findings)
		}
	}
	if r.Findings[0].ID != "CKV_AWS_999" || r.Findings[1].ID != "GATE-ERROR" {
		t.Errorf("blocking findings must sort by tool then ID: %+v", r.Findings[:2])
	}
	if r.Tools[0].Tool != "checkov" || r.Tools[2].Tool != "trivy" {
		t.Errorf("tools must be sorted: %+v", r.Tools)
	}
	b, a, adv := r.Counts()
	if b != 2 || a != 2 || adv != 1 {
		t.Errorf("counts = %d/%d/%d, want 2 blocking, 2 accepted, 1 advisory", b, a, adv)
	}
}

func TestFinaliseRegisterScopedByAppResourceAndExpiry(t *testing.T) {
	c := &config.Config{AcceptedRisks: []config.AcceptedRisk{
		{IDs: []string{"CKV_AWS_260"}, Environments: []string{"dev"}, Apps: []string{"internal-app"}, Resources: []string{"*aws_vpc_security_group_ingress_rule.*"}, Reason: "internal test"},
		{IDs: []string{"CKV_AWS_2"}, Environments: []string{"dev"}, Apps: []string{"llm-gateway-demo"}, Owner: "o", Expires: "2000-01-01", Reason: "expired"},
	}}
	fs := func() []Finding {
		return []Finding{
			{Tool: "checkov", ID: "CKV_AWS_260", Blocking: true, Resource: `module.alb.aws_vpc_security_group_ingress_rule.listener["0.0.0.0/0"]`},
			{Tool: "checkov", ID: "CKV_AWS_2", Blocking: true, Resource: "module.alb.aws_lb_listener.http"},
		}
	}
	own := &Report{Environment: "dev", App: "internal-app", Findings: fs()}
	finalise(own, c)
	if f := byID(own.Findings)["CKV_AWS_260"]; f.Blocking {
		t.Errorf("the app named in the entry should be accepted: %+v", f)
	}
	other := &Report{Environment: "dev", App: "llm-gateway-demo", Findings: fs()}
	finalise(other, c)
	o := byID(other.Findings)
	if f := o["CKV_AWS_260"]; !f.Blocking || f.Accepted != "" {
		t.Errorf("another app's exception must not apply: %+v", f)
	}
	if f := o["CKV_AWS_2"]; !f.Blocking || f.AcceptanceExpired == "" {
		t.Errorf("an expired exception must block and be reported: %+v", f)
	}
	if !other.Blocked {
		t.Error("report must be blocked")
	}
}
