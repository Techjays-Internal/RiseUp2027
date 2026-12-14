package report

import (
	"errors"
	"os"
	"strings"
	"testing"
	"time"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/gates"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/tf"
)

// Fixture: one create with a sensitive attribute and a password-named key, one update,
// one replace, one delete, one no-op and one data read.
// fakePW is substituted at runtime so repository secret scanners do not flag the test source.
var fakePW = "hunter2" + "-plain"

const planFixtureTemplate = `{"resource_changes":[
 {"address":"module.db.aws_db_instance.this","module_address":"module.db","mode":"managed","type":"aws_db_instance",
  "change":{"actions":["create"],"before":null,
   "after":{"identifier":"shop-db","password":"__FAKE_PW__","engine":"postgres","tags":{"app":"shop"}},
   "after_unknown":{"arn":true},"before_sensitive":false,"after_sensitive":{"password":true}}},
 {"address":"module.secrets.aws_secretsmanager_secret_version.this[\"db-url\"]","module_address":"module.secrets","mode":"managed","type":"aws_secretsmanager_secret_version",
  "change":{"actions":["create"],"before":null,"after":{"secret_string":"postgresql://app:s3cr3tpw@db:5432/x","secret_id":"arn:1"},
   "after_unknown":{},"before_sensitive":false,"after_sensitive":{}}},
 {"address":"module.web.aws_ecs_service.this","module_address":"module.web","mode":"managed","type":"aws_ecs_service",
  "change":{"actions":["update"],"before":{"desired_count":1,"name":"web"},"after":{"desired_count":2,"name":"web"},
   "after_unknown":{},"before_sensitive":{},"after_sensitive":{}}},
 {"address":"module.web.aws_ecs_task_definition.this","module_address":"module.web","mode":"managed","type":"aws_ecs_task_definition",
  "change":{"actions":["delete","create"],"before":{"family":"web","container_definitions":"[{\"name\":\"web\",\"image\":\"nginx:1.27\"}]"},
   "after":{"family":"web","container_definitions":"[{\"name\":\"web\",\"image\":\"nginx:1.29\"}]"},"after_unknown":{"arn":true},"before_sensitive":{},"after_sensitive":{}}},
 {"address":"aws_s3_bucket.old","module_address":"","mode":"managed","type":"aws_s3_bucket",
  "change":{"actions":["delete"],"before":{"bucket":"old-bucket"},"after":null,"after_unknown":{},"before_sensitive":{},"after_sensitive":false}},
 {"address":"module.kms.aws_kms_key.this","module_address":"module.kms","mode":"managed","type":"aws_kms_key",
  "change":{"actions":["no-op"],"before":{"description":"k"},"after":{"description":"k"},"after_unknown":{},"before_sensitive":{},"after_sensitive":{}}},
 {"address":"data.aws_region.current","mode":"data","type":"aws_region","change":{"actions":["read"]}}]}`

func input() Input {
	return Input{
		App: "shop", Environment: "dev", RunID: "20261203T000000Z", Kind: "deploy", Outcome: "awaiting approval",
		Target: "aws / serverless-container", TargetName: "ECS Fargate", Started: time.Unix(0, 0), Fingerprint: "abcdef0123456789abcdef",
		SpecYAML: "apiVersion: infra-pilot/v1\napp: shop\n", PlanJSON: []byte(planFixture()),
		Summary:  &tf.Summary{Replace: 1, Delete: 1, Risky: []tf.Change{{Address: "aws_s3_bucket.old", Actions: []string{"delete"}}}},
		PlanText: "Terraform will perform the following actions:\n", Spec: &spec.Spec{Notes: []string{"assumed port 80"}},
		Gates: &gates.Report{MonthlyCost: "12.30 USD/month", Tools: []gates.ToolResult{{Tool: "checkov", Status: "findings", Findings: 2}},
			Findings: []gates.Finding{
				{Tool: "conftest", ID: "IP-001", Title: "privileged", Blocking: true},
				{Tool: "checkov", ID: "CKV_AWS_293", Title: "deletion protection", Accepted: "dev database"},
				{Tool: "tflint", ID: "unused", Title: "unused variable"},
			}},
		Cost: &tf.Cost{Source: "built-in estimate", Basis: "approx., us-east-1 on-demand, " + tf.PriceDate, MonthlyUSD: 32.85, DailyUSD: 1.08,
			Lines:        []tf.CostLine{{Type: "aws_nat_gateway", Label: "NAT gateway", Count: 1, MonthlyUSD: 32.85, Basis: "$0.045/h"}, {Type: "aws_s3_bucket", Label: "s3 bucket", Count: 1, Usage: true, Basis: "usage-based"}},
			NotEstimated: []string{"aws_redshift_cluster ×1"}, Assumptions: []string{"NAT gateway data processing excluded."}},
		Review:         &Review{RiskLevel: "low", Summary: "Creates a database.", Recommendation: "approve_with_caution", Rationale: "ok", Concerns: []ReviewConcern{{Severity: "medium", Area: "db", Issue: "no multi-az", Recommendation: "enable in prod"}}},
		TerraformFiles: []File{{Name: "main.tf", Content: "module \"db\" {\n  source = \"../m\"\n}\n"}},
	}
}

// Plan-verified false positives get their own section and count, never "advisory".
func TestHTMLVerifiedFalsePositives(t *testing.T) {
	in := input()
	in.Gates.Findings = append(in.Gates.Findings, gates.Finding{Tool: "trivy", ID: "AWS-0086", Title: "block public ACLs",
		Resource: "aws_s3_bucket.this_x", Verified: "verified false positive: module.data.aws_s3_bucket_public_access_block.this"})
	v, err := in.view()
	if err != nil {
		t.Fatal(err)
	}
	if len(v.Verified) != 1 || len(v.Advisory) != 1 || len(v.Accepted) != 1 {
		t.Fatalf("verified %d advisory %d accepted %d", len(v.Verified), len(v.Advisory), len(v.Accepted))
	}
	b, err := HTML(in)
	if err != nil {
		t.Fatal(err)
	}
	for _, want := range []string{`id="checks-verified"`, "1 accepted (risk register) · 1 verified false positive · 1 advisory", "module.data.aws_s3_bucket_public_access_block.this"} {
		if !strings.Contains(string(b), want) {
			t.Errorf("report missing %q", want)
		}
	}
}

func TestHTMLHasAllSections(t *testing.T) {
	b, err := HTML(input())
	if err != nil {
		t.Fatal(err)
	}
	h := string(b)
	for _, id := range []string{`id="summary"`, `id="plan"`, `id="controls"`, `id="review"`, `id="code"`, `id="spec"`, `id="meta"`, `<nav id="toc"`, "infra-pilot apply --app shop",
		`id="cost"`, "~$1.08/day · $32.85/month (built-in estimate)", "built-in estimate (approx., us-east-1 on-demand, " + tf.PriceDate + ")",
		"Biggest cost drivers: <b>NAT gateway</b> $1.08/day", "aws_redshift_cluster ×1", "$0 fixed", "NAT gateway data processing excluded."} {
		if !strings.Contains(h, id) {
			t.Errorf("report missing %s", id)
		}
	}
	// Self-contained: inline CSS/JS only, no external scripts, styles, fonts or images.
	for _, ext := range []string{"http://", "https://", "src=", "<link", "@import", "url("} {
		if strings.Contains(h, ext) {
			t.Errorf("report must be self-contained, found %q", ext)
		}
	}
	if strings.Count(h, "<script>") != 1 || strings.Count(h, "<style>") != 1 {
		t.Error("expected exactly one inline script and one inline style block")
	}
	if !strings.Contains(h, "@media print") {
		t.Error("print styles expected")
	}
	// Light theme only: no dark-mode overrides, and the page declares a light colour scheme.
	if strings.Contains(h, "prefers-color-scheme") || !strings.Contains(h, `content="light only"`) {
		t.Error("the report is light-only")
	}
}

// Every table-of-contents link points at an element that exists, and the TOC covers the
// sub-sections (plan by resource type, the three kinds of findings, AI concerns, code files).
func TestTableOfContents(t *testing.T) {
	b, _ := HTML(input())
	h := string(b)
	nav := h[strings.Index(h, `<nav id="toc"`):strings.Index(h, "</nav>")]
	for _, want := range []string{"#summary", "#plan", "#plan-aws-db-instance", "#plan-aws-s3-bucket", "#plan-text",
		"#controls", "#checks-tools", "#checks-blocking", "#checks-accepted", "#checks-advisory",
		"#review", "#review-summary", "#review-concerns", "#review-rationale", "#code", "#code-main-tf", "#spec", "#spec-yaml", "#meta", "#destructive", "#cost", "#cost-breakdown", "#cost-unknown", "#cost-assumptions"} {
		if !strings.Contains(nav, `href="`+want+`"`) {
			t.Errorf("TOC missing %s", want)
		}
	}
	for _, part := range strings.Split(nav, `href="#`)[1:] {
		id := part[:strings.Index(part, `"`)]
		if !strings.Contains(h, `id="`+id+`"`) {
			t.Errorf("TOC link #%s has no target", id)
		}
	}
}

func TestHero(t *testing.T) {
	in := input()
	in.Gates.Blocked = true
	b, _ := HTML(in)
	h := string(b)
	hero := h[strings.Index(h, `<header class="hero">`):strings.Index(h, "</header>")]
	for _, want := range []string{`<span class="label-pill">Deployment review</span>`, "<h1>shop is <em>blocked.</em></h1>",
		"Environment <b>dev</b>", "Cloud <b>AWS</b>", "Runtime <b>ECS Fargate</b>", `class="status bad"`, ">Blocked<",
		"changes 5 resources: 2 to create, 1 to update, 1 to replace and 1 to delete.", "1 blocking finding(s) must be fixed",
		`<a class="btn primary" href="#plan">`, `href="#code"`, `href="#review"`} {
		if !strings.Contains(hero, want) {
			t.Errorf("hero missing %q", want)
		}
	}
	overview := h[strings.Index(h, `<section id="summary"`):strings.Index(h, `<section id="plan"`)]
	for _, want := range []string{"5 changes", `<span class="tag create">&#43;2 create</span>`, `<span class="tag update">~1 update</span>`,
		`<span class="tag replace">±1 replace</span>`, `<span class="tag delete">−1 delete</span>`, "1 blocking",
		"1 accepted (risk register) · 1 advisory", "Low risk", "approve with caution", "~$1.08/day · $32.85/month (built-in estimate)", "20261203T000000Z",
		"Blocked — approval is refused"} {
		if !strings.Contains(overview, want) {
			t.Errorf("overview missing %q", want)
		}
	}
	if strings.Contains(hero+overview, "No changes") {
		t.Error("a plan with changes must not say no changes")
	}
}

func TestHeadline(t *testing.T) {
	for _, c := range []struct {
		mutate func(*Input)
		want   string
	}{
		{func(in *Input) { in.Gates.Findings = in.Gates.Findings[1:] }, "<h1>shop is <em>ready for approval.</em></h1>"},
		{func(in *Input) { in.PlanJSON = []byte(`{"resource_changes":[]}`); in.Gates.Findings = nil }, "<h1>shop is <em>up to date.</em></h1>"},
		{func(in *Input) { in.Gates.Blocked = true }, "<h1>shop is <em>blocked.</em></h1>"},
		{func(in *Input) { in.Outcome = "deployed and healthy" }, "<h1>shop is <em>deployed.</em></h1>"},
		{func(in *Input) {
			in.Kind = "destroy"
			in.PlanJSON = []byte(`{"resource_changes":[]}`)
		}, `<span class="label-pill">Destroy review</span>`},
	} {
		in := input()
		c.mutate(&in)
		b, err := HTML(in)
		if err != nil {
			t.Fatal(err)
		}
		if !strings.Contains(string(b), c.want) {
			t.Errorf("missing %q", c.want)
		}
	}
}

func TestStatusBadge(t *testing.T) {
	for _, c := range []struct {
		mutate func(*Input)
		want   string
	}{
		{func(in *Input) { in.Gates.Findings = in.Gates.Findings[1:] }, "Awaiting approval"},
		{func(in *Input) { in.Gates.Blocked = true }, "Blocked"},
		{func(in *Input) { in.Outcome = "deployed and healthy" }, "Deployed"},
		{func(in *Input) { in.Outcome = "apply failed" }, "Failed"},
		{func(in *Input) { in.Outcome = "not approved: approval declined" }, "Not approved"},
		{func(in *Input) {
			in.Gates.Findings = in.Gates.Findings[1:]
			in.Approval = &approval.Record{Approver: "neville", ApprovedAt: time.Unix(0, 0)}
		}, "Approved"},
		{func(in *Input) { in.PlanJSON = []byte(`{"resource_changes":[]}`); in.Outcome = "up to date" }, "No changes"},
	} {
		in := input()
		c.mutate(&in)
		v, err := in.view()
		if err != nil {
			t.Fatal(err)
		}
		if v.State.Label != c.want {
			t.Errorf("state = %q, want %q (outcome %q)", v.State.Label, c.want, in.Outcome)
		}
	}
}

func TestZeroChangePlan(t *testing.T) {
	in := input()
	in.PlanJSON = []byte(`{"resource_changes":[{"address":"module.kms.aws_kms_key.this","mode":"managed","type":"aws_kms_key","change":{"actions":["no-op"]}}]}`)
	in.Gates.Findings = nil
	b, err := HTML(in)
	if err != nil {
		t.Fatal(err)
	}
	h := string(b)
	for _, want := range []string{"No changes — infrastructure already matches", `class="status info"`, ">No changes<", "Nothing to approve"} {
		if !strings.Contains(h, want) {
			t.Errorf("zero-change report missing %q", want)
		}
	}
	if strings.Contains(h, "&#43;0 create") || strings.Contains(h, "<th>Resource type</th>") {
		t.Error("zero-change report must not show empty plan counts or an empty type table")
	}
	in.Kind = "destroy"
	b, _ = HTML(in)
	if !strings.Contains(string(b), "Nothing to destroy — no resources are deployed") {
		t.Error("empty destroy plan must say nothing to destroy")
	}
}

// AI text, findings, Terraform and spec content are escaped everywhere, including inside the
// table of contents, attributes and the code tables.
func TestHTMLEscapesContent(t *testing.T) {
	in := input()
	evil := `<script>alert("x")</script><img src=x onerror=alert(1)>`
	in.App = "shop" + evil
	in.Review.Summary = evil
	in.Review.KeyChanges = []string{evil}
	in.Review.Rationale = evil
	in.Review.Concerns[0].Issue = evil
	in.Gates.Findings[1].Accepted = evil
	in.Gates.Findings[2].Title = evil
	in.TerraformFiles = []File{{Name: "x" + evil + ".tf", Content: "locals {\n  s = \"" + evil + "\"\n}\n"}}
	in.SpecYAML = "note: " + evil + "\n"
	in.PlanText = evil
	in.Meta = [][2]string{{"Image: " + evil, evil}}
	b, err := HTML(in)
	if err != nil {
		t.Fatal(err)
	}
	h := string(b)
	if strings.Contains(h, "<script>alert") || strings.Contains(h, "<img src=x") || strings.Contains(h, "onerror=alert(1)>") {
		t.Fatal("unescaped content in the report")
	}
	if !strings.Contains(h, "&lt;script&gt;alert(&#34;x&#34;)&lt;/script&gt;") {
		t.Error("expected HTML-escaped content")
	}
	if strings.Count(h, "<script>") != 1 {
		t.Error("only the report's own script may be present")
	}
}

func TestTypeGroups(t *testing.T) {
	cs, _ := ParsePlan([]byte(planFixture()))
	gs := TypeGroups(cs)
	if len(gs) != 5 {
		t.Fatalf("groups %+v", gs)
	}
	// Types with deletions or replacements first.
	if gs[0].Type != "aws_ecs_task_definition" && gs[0].Type != "aws_s3_bucket" {
		t.Errorf("destructive types must come first: %s", gs[0].Type)
	}
	for _, g := range gs {
		if g.ID != "plan-"+slug(g.Type) || strings.ContainsAny(g.ID, "_.") {
			t.Errorf("bad anchor %q", g.ID)
		}
	}
	if slug(`main.tf`) != "main-tf" || slug(`a__b--c`) != "a-b-c" {
		t.Error("slug")
	}
}

func TestSensitiveValuesMasked(t *testing.T) {
	b, _ := HTML(input())
	h := string(b)
	for _, leak := range []string{fakePW, "s3cr3tpw"} {
		if strings.Contains(h, leak) {
			t.Errorf("sensitive value %q leaked into report", leak)
		}
	}
	if !strings.Contains(h, Masked) {
		t.Error("expected masked marker")
	}
	txt, _ := Text(input(), "all")
	for _, leak := range []string{fakePW, "s3cr3tpw"} {
		if strings.Contains(txt, leak) {
			t.Errorf("sensitive value %q leaked into text view", leak)
		}
	}
}

func TestGroupingByActionAndModule(t *testing.T) {
	cs, err := ParsePlan([]byte(planFixture()))
	if err != nil {
		t.Fatal(err)
	}
	c := Counts(cs)
	if c["create"] != 2 || c["update"] != 1 || c["replace"] != 1 || c["delete"] != 1 || len(cs) != 5 {
		t.Fatalf("counts %v (len %d): no-op and data reads must be excluded", c, len(cs))
	}
	gs := Groups(cs)
	if gs[0].Action != "delete" || gs[len(gs)-1].Action != "create" {
		t.Errorf("destructive actions must come first: %v", gs)
	}
	for _, g := range gs {
		if g.Action == "update" {
			for _, a := range g.Changes[0].Attrs {
				if a.Name == "name" {
					t.Error("update must list only changed attributes")
				}
			}
		}
		if g.Module == "(root)" && g.Action != "delete" {
			t.Errorf("root resource grouped wrongly: %+v", g)
		}
	}
}

func TestTextSections(t *testing.T) {
	for _, s := range append(Sections, "all") {
		out, err := Text(input(), s)
		if err != nil || out == "" {
			t.Errorf("section %s: %v", s, err)
		}
	}
	if _, err := Text(input(), "nope"); err == nil {
		t.Error("unknown section must error")
	}
	ctl, _ := Text(input(), "controls")
	if !strings.Contains(ctl, "accepted: dev database") || !strings.Contains(ctl, "BLOCKING (1)") {
		t.Errorf("controls section incomplete:\n%s", ctl)
	}
}

func planFixture() string { return strings.ReplaceAll(planFixtureTemplate, "__FAKE_PW__", fakePW) }

// TestWriteSample renders the fixture to IP_REPORT_SAMPLE (a file path) for a visual check.
func TestWriteSample(t *testing.T) {
	out := os.Getenv("IP_REPORT_SAMPLE")
	if out == "" {
		t.Skip("set IP_REPORT_SAMPLE to write a sample report")
	}
	in := input()
	in.Gates.Findings[0].Blocking = false // a typical plan awaiting approval
	in.Review.KeyChanges = []string{"Creates a PostgreSQL database", "Scales web to 2 tasks"}
	b, err := HTML(in)
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(out, b, 0o644); err != nil {
		t.Fatal(err)
	}
}

const lsJSON = `{"LSHandlers":[
 {"LSHandlerContentType":"public.html","LSHandlerRoleAll":"dev.zed.zed"},
 {"LSHandlerPreferredVersions":{"LSHandlerRoleAll":"-"},"LSHandlerRoleAll":"com.google.chrome","LSHandlerURLScheme":"https"},
 {"LSHandlerRoleAll":"com.apple.safari","LSHandlerURLScheme":"http"}]}`

// fakeExec records commands; fail lists commands (joined by spaces) that should fail.
type fakeExec struct {
	calls []string
	out   map[string]string
	fail  map[string]bool
}

func (f *fakeExec) run(name string, args ...string) (string, error) {
	c := strings.Join(append([]string{name}, args...), " ")
	f.calls = append(f.calls, c)
	if f.fail[name] || f.fail[c] {
		return "", errors.New("failed")
	}
	return f.out[name], nil
}

func withFakes(t *testing.T, os string, f *fakeExec) {
	t.Helper()
	oldRun, oldOS, oldHome := runCmd, goos, homeDir
	t.Cleanup(func() { runCmd, goos, homeDir = oldRun, oldOS, oldHome })
	runCmd, goos = f.run, os
	homeDir = func() (string, error) { return "/Users/me", nil }
}

func TestOpenHTMLInDefaultBrowser(t *testing.T) {
	cases := []struct {
		name string
		os   string
		path string
		f    *fakeExec
		want []string
	}{
		{"mac html uses the https handler", "darwin", "/r/review.html", &fakeExec{out: map[string]string{"plutil": lsJSON}},
			[]string{"plutil -convert json -o - /Users/me/Library/Preferences/com.apple.LaunchServices/com.apple.launchservices.secure.plist", "open -b com.google.chrome /r/review.html"}},
		{"mac html, LaunchServices unreadable", "darwin", "/r/review.html", &fakeExec{fail: map[string]bool{"plutil": true}},
			[]string{"plutil -convert json -o - /Users/me/Library/Preferences/com.apple.LaunchServices/com.apple.launchservices.secure.plist", "open /r/review.html"}},
		{"mac html, browser launch fails", "darwin", "/r/review.html", &fakeExec{out: map[string]string{"plutil": lsJSON}, fail: map[string]bool{"open -b com.google.chrome /r/review.html": true}},
			[]string{"plutil -convert json -o - /Users/me/Library/Preferences/com.apple.LaunchServices/com.apple.launchservices.secure.plist", "open -b com.google.chrome /r/review.html", "open /r/review.html"}},
		{"mac markdown uses its default app", "darwin", "/r/diagnosis.md", &fakeExec{out: map[string]string{"plutil": lsJSON}},
			[]string{"open /r/diagnosis.md"}},
		{"linux", "linux", "/r/review.html", &fakeExec{}, []string{"xdg-open /r/review.html"}},
	}
	for _, c := range cases {
		withFakes(t, c.os, c.f)
		if err := Open(c.path); err != nil {
			t.Errorf("%s: %v", c.name, err)
		}
		if strings.Join(c.f.calls, "\n") != strings.Join(c.want, "\n") {
			t.Errorf("%s:\n got %q\nwant %q", c.name, c.f.calls, c.want)
		}
	}
}

func TestHandlerFor(t *testing.T) {
	if got := handlerFor(lsJSON, "https", "http"); got != "com.google.chrome" {
		t.Errorf("https handler %q", got)
	}
	noHTTPS := `{"LSHandlers":[{"LSHandlerRoleAll":"com.apple.safari","LSHandlerURLScheme":"http"}]}`
	if got := handlerFor(noHTTPS, "https", "http"); got != "com.apple.safari" {
		t.Errorf("http fallback %q", got)
	}
	if handlerFor("not json", "https") != "" || handlerFor(`{}`, "https") != "" {
		t.Error("no handler must give \"\"")
	}
}
