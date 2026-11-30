package eval

import (
	"strings"
	"testing"
	"time"
)

var voting = Case{
	Name: "voting",
	Services: []ExpectedService{
		{Name: "vote", Public: true}, {Name: "result", Public: true}, {Name: "worker"},
	},
	OptionalServices: []string{"seed"},
	Datastores:       []string{"redis", "postgres"},
	Constraints:      Constraints{ForbiddenTargets: []string{"gcp:serverless-container", "*:function"}},
}

func TestDetect(t *testing.T) {
	cases := []struct {
		name            string
		spec            SpecResult
		svcP, svcR      float64
		pubP, pubR      float64
		dsP, dsR        float64
		missing, extras string
	}{
		{"perfect, fuzzy names", SpecResult{Valid: true,
			Services:   []ObservedService{{"vote-app", true}, {"result", true}, {"Worker", false}, {"seed", false}},
			Datastores: []string{"postgres", "redis"}}, 1, 1, 1, 1, 1, 1, "", ""},
		{"missing worker, extra nginx, wrong public", SpecResult{Valid: true,
			Services:   []ObservedService{{"vote", true}, {"result", false}, {"nginx", true}},
			Datastores: []string{"redis", "mysql"}}, 2.0 / 3, 2.0 / 3, 1.0 / 2, 1.0 / 2, 1.0 / 2, 1.0 / 2, "worker", "nginx"},
		{"empty spec", SpecResult{Valid: true}, 1, 0, 1, 0, 1, 0, "vote,result,worker", ""},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			d := Detect(voting, tc.spec)
			check := func(what string, got, want float64) {
				if diff := got - want; diff > 1e-9 || diff < -1e-9 {
					t.Errorf("%s = %.3f, want %.3f", what, got, want)
				}
			}
			check("service precision", d.Services.Precision, tc.svcP)
			check("service recall", d.Services.Recall, tc.svcR)
			check("public precision", d.Public.Precision, tc.pubP)
			check("public recall", d.Public.Recall, tc.pubR)
			check("datastore precision", d.Datastores.Precision, tc.dsP)
			check("datastore recall", d.Datastores.Recall, tc.dsR)
			if got := strings.Join(d.Services.Missing, ","); got != tc.missing {
				t.Errorf("missing = %q, want %q", got, tc.missing)
			}
			if got := strings.Join(d.Services.Extra, ","); got != tc.extras {
				t.Errorf("extra = %q, want %q", got, tc.extras)
			}
		})
	}
}

func TestMatchServicesPrefersExact(t *testing.T) {
	exp := []ExpectedService{{Name: "cart"}, {Name: "cartservice"}}
	got := []ObservedService{{Name: "cartservice"}, {Name: "cart"}}
	pair := matchServices(exp, got)
	if pair[0] != 1 || pair[1] != 0 {
		t.Fatalf("pair = %v, want [1 0]", pair)
	}
}

func TestCheckTarget(t *testing.T) {
	cases := []struct {
		c         Case
		cloud, rt string
		ok        bool
	}{
		{voting, "aws", "serverless-container", true},
		{voting, "gcp", "serverless-container", false},
		{voting, "aws", "function", false},
		{voting, "gcp", "kubernetes", true},
		{Case{Constraints: Constraints{AllowedTargets: []string{"aws:function"}}}, "aws", "function", true},
		{Case{Constraints: Constraints{AllowedTargets: []string{"aws:function"}}}, "gcp", "function", false},
		{Case{}, "", "", false},
	}
	for _, tc := range cases {
		if ok, why := CheckTarget(tc.c, tc.cloud, tc.rt); ok != tc.ok {
			t.Errorf("%s:%s ok=%v (%s), want %v", tc.cloud, tc.rt, ok, why, tc.ok)
		}
	}
}

func TestClassifyProblems(t *testing.T) {
	g, v := ClassifyProblems([]string{
		`main.tf line 4: module source "x" is not a library module (use MODULES/<cloud>/<name>)`,
		"main.tf:12: error: Unsupported argument. An argument named \"foo\" is not expected here.",
		"terraform init: exit status 1",
		"main_tf is empty: write the complete main.tf (needs were already answered)",
	})
	if g != 2 || v != 2 {
		t.Fatalf("guard=%d validate=%d, want 2 2", g, v)
	}
}

func goodResult(mode string) Result {
	return Result{Case: "voting", Mode: mode,
		Target: TargetResult{Cloud: "aws", Runtime: "serverless-container"},
		Spec: SpecResult{Valid: true, Services: []ObservedService{{"vote", true}, {"result", true}, {"worker", false}},
			Datastores: []string{"redis", "postgres"}},
		Terraform: TerraformResult{Valid: true, ValidFirstTry: true},
		Gates:     GatesResult{Ran: true},
	}
}

func TestJudge(t *testing.T) {
	cases := []struct {
		name   string
		mutate func(*Result)
		pass   bool
		reason string
	}{
		{"all good", func(*Result) {}, true, ""},
		{"forbidden target", func(r *Result) { r.Target.Cloud = "gcp" }, false, "target"},
		{"spec invalid", func(r *Result) { r.Spec = SpecResult{Error: "bad port\nmore"} }, false, "spec invalid: bad port"},
		{"missing datastore", func(r *Result) { r.Spec.Datastores = []string{"redis"} }, false, "datastores missing: postgres"},
		{"terraform invalid", func(r *Result) { r.Terraform = TerraformResult{Error: "still fails"} }, false, "terraform not valid"},
		{"blocking finding", func(r *Result) { r.Gates.Blocking, r.Gates.BlockingIDs = 1, []string{"tflint:x"} }, false, "1 blocking"},
		{"repairs alone still pass", func(r *Result) { r.Terraform.ValidFirstTry, r.Terraform.RepairRounds = false, 2 }, true, ""},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			r := goodResult(ModeOffline)
			tc.mutate(&r)
			Judge(voting, &r)
			if r.Passed != tc.pass {
				t.Fatalf("passed=%v failures=%v", r.Passed, r.Failures)
			}
			if tc.reason != "" && !strings.Contains(strings.Join(r.Failures, ";"), tc.reason) {
				t.Errorf("failures %v do not mention %q", r.Failures, tc.reason)
			}
		})
	}
}

func TestJudgePlanMode(t *testing.T) {
	r := goodResult(ModePlan)
	Judge(voting, &r)
	if r.Passed {
		t.Fatal("plan mode without a plan must fail")
	}
	r = goodResult(ModePlan)
	r.Plan = &PlanResult{OK: true, Create: 30}
	r.Review = &ReviewResult{Recommendation: "do_not_approve", Risk: "high"}
	Judge(voting, &r)
	if r.Passed {
		t.Fatal("a do_not_approve review must fail the case")
	}
	r.Review.Recommendation = "approve_with_caution"
	Judge(voting, &r)
	if !r.Passed {
		t.Fatalf("failures: %v", r.Failures)
	}
}

func TestSummariseAndCompare(t *testing.T) {
	a := goodResult(ModeOffline)
	a.AI = AIUsage{Calls: 3, InputTokens: 1000, OutputTokens: 500, CostUSD: 0.30}
	a.Wall = 60 * time.Second
	b := goodResult(ModeOffline)
	b.Terraform = TerraformResult{Valid: true, RepairRounds: 2, GuardViolations: 1}
	b.Gates.Blocking = 2
	b.AI = AIUsage{Calls: 5, CostUSD: 0.50}
	b.Wall = 120 * time.Second
	Judge(voting, &a)
	Judge(voting, &b)
	before := Summarise([]Result{a, b})
	if before.Passed != 1 || before.PassRate != 0.5 || before.MeanRepairRounds != 1 || before.BlockingPerCase != 1 ||
		before.TFFirstTryRate != 0.5 || before.AICalls != 8 || before.MeanWall != 90*time.Second || before.GuardViolations != 1 {
		t.Fatalf("aggregate = %+v", before)
	}
	if d := before.CostPerCaseUSD - 0.40; d > 1e-9 || d < -1e-9 {
		t.Fatalf("cost per case = %v", before.CostPerCaseUSD)
	}
	b2 := goodResult(ModeOffline)
	b2.Wall = 60 * time.Second
	Judge(voting, &b2)
	after := Summarise([]Result{a, b2})
	verdict := map[string]string{}
	for _, d := range Compare(before, after) {
		verdict[d.Metric] = d.Verdict
	}
	for m, want := range map[string]string{"pass_rate": "better", "mean_repair_rounds": "better", "mean_blocking_findings": "better",
		"mean_wall_seconds": "better", "spec_valid_rate": "same", "cost_per_case_usd": "better"} {
		if verdict[m] != want {
			t.Errorf("%s verdict = %q, want %q", m, verdict[m], want)
		}
	}
	if v := Compare(after, before); v[0].Verdict != "worse" {
		t.Errorf("reverse pass_rate verdict = %q, want worse", v[0].Verdict)
	}
}

func TestSummariseEmpty(t *testing.T) {
	if a := Summarise(nil); a.Cases != 0 || a.PassRate != 0 {
		t.Fatalf("%+v", a)
	}
}

func TestDetectOptionalResources(t *testing.T) {
	c := Case{Services: []ExpectedService{{Name: "web", Aliases: []string{"nginx"}, Public: true}}, OptionalResources: []string{"bucket", "cdn"}}
	d := Detect(c, SpecResult{Valid: true, Services: []ObservedService{{"nginx", true}}, Resources: []string{"cdn", "queue"}})
	if d.Services.Recall != 1 || d.Public.Recall != 1 || d.Resources.Recall != 1 || d.Resources.Precision != 0 || d.Resources.Extra[0] != "queue" {
		t.Fatalf("%+v", d)
	}
}
