package config

import (
	"strings"
	"testing"
	"time"
)

func riskConfig(risks ...AcceptedRisk) *Config {
	c := &Config{LLM: LLM{Provider: "claude-code"}, AcceptedRisks: risks}
	c.defaults()
	return c
}

var riskDay = time.Date(2026, 12, 8, 9, 0, 0, 0, time.UTC)

func TestRiskScopedToAppDoesNotLeakToOtherApps(t *testing.T) {
	c := riskConfig(AcceptedRisk{IDs: []string{"CKV_AWS_260"}, Environments: []string{"dev"}, Apps: []string{"internal-app"}, Reason: "internal test"})
	if r, _ := c.AcceptedFor(RiskQuery{ID: "CKV_AWS_260", Env: "dev", App: "internal-app", Now: riskDay}); r == "" {
		t.Error("the scoped app should be accepted")
	}
	if r, _ := c.AcceptedFor(RiskQuery{ID: "CKV_AWS_260", Env: "dev", App: "llm-gateway-demo", Now: riskDay}); r != "" {
		t.Errorf("another app must not use this exception: %q", r)
	}
	if c.Accepted("CKV_AWS_260", "dev") != "" {
		t.Error("a query without an app must not match an app-scoped entry (fail closed)")
	}
}

func TestRiskScopedToResourceGlobs(t *testing.T) {
	c := riskConfig(AcceptedRisk{IDs: []string{"CKV_AWS_2", "AWS-0053"}, Environments: []string{"dev"},
		Resources: []string{"*aws_lb_listener.*", "aws_lb.this_*"}, Reason: "http listener"})
	cases := map[string]bool{
		"module.alb.aws_lb_listener.http": true,
		"aws_lb.this_058c2d47":            true,
		"module.alb.aws_lb.this":          false, // not covered by either glob
		"":                                false, // no address: fail closed
	}
	for res, want := range cases {
		r, _ := c.AcceptedFor(RiskQuery{ID: "CKV_AWS_2", Env: "dev", Resource: res, Now: riskDay})
		if (r != "") != want {
			t.Errorf("resource %q: accepted=%v, want %v", res, r != "", want)
		}
	}
	if !globMatch(`*listener["0.0.0.0/0"]`, `module.alb.aws_vpc_security_group_ingress_rule.listener["0.0.0.0/0"]`) {
		t.Error("globs must treat dots and brackets literally")
	}
}

func TestRiskExpiryStopsAcceptingAndIsReported(t *testing.T) {
	c := riskConfig(AcceptedRisk{IDs: []string{"X"}, Environments: []string{"dev"}, Owner: "Neville", Expires: "2026-12-31", Reason: "until year end"})
	if r, exp := c.AcceptedFor(RiskQuery{ID: "X", Env: "dev", Now: time.Date(2026, 12, 31, 23, 59, 0, 0, time.UTC)}); r == "" || exp != "" {
		t.Errorf("the expiry day itself still applies: reason %q expired %q", r, exp)
	}
	r, exp := c.AcceptedFor(RiskQuery{ID: "X", Env: "dev", Now: time.Date(2027, 1, 1, 0, 0, 0, 0, time.UTC)})
	if r != "" {
		t.Errorf("an expired entry must not accept: %q", r)
	}
	if !strings.Contains(exp, "expired on 2026-12-31") || !strings.Contains(exp, "Neville") {
		t.Errorf("the expired entry should be reported with owner and date: %q", exp)
	}
	if got := c.ExpiredRisks(time.Date(2027, 1, 2, 0, 0, 0, 0, time.UTC)); len(got) != 1 {
		t.Errorf("ExpiredRisks = %v", got)
	}
	if got := c.ExpiredRisks(riskDay); len(got) != 0 {
		t.Errorf("nothing has expired yet: %v", got)
	}
}

func TestRiskLaterValidEntryWinsOverExpiredOne(t *testing.T) {
	c := riskConfig(
		AcceptedRisk{IDs: []string{"X"}, Environments: []string{"dev"}, Owner: "a", Expires: "2026-01-31", Reason: "old"},
		AcceptedRisk{IDs: []string{"X"}, Environments: []string{"dev"}, Owner: "b", Expires: "2026-12-31", Reason: "renewed"},
	)
	if r, exp := c.AcceptedFor(RiskQuery{ID: "X", Env: "dev", Now: riskDay}); r != "renewed" || exp != "" {
		t.Errorf("got reason %q expired %q, want the renewed entry", r, exp)
	}
}

func TestRiskValidation(t *testing.T) {
	bad := map[string]AcceptedRisk{
		"bad expiry date":      {IDs: []string{"X"}, Environments: []string{"dev"}, Owner: "o", Expires: "31/12/2026", Reason: "r"},
		"expiry without owner": {IDs: []string{"X"}, Environments: []string{"dev"}, Expires: "2026-12-31", Reason: "r"},
		"expires before approval": {IDs: []string{"X"}, Environments: []string{"dev"}, Owner: "o", Approved: "2026-12-08",
			Expires: "2026-12-01", Reason: "r"},
		"bad approved date": {IDs: []string{"X"}, Environments: []string{"dev"}, Approved: "yesterday", Reason: "r"},
		"bad app name":      {IDs: []string{"X"}, Environments: []string{"dev"}, Apps: []string{"Shop App"}, Reason: "r"},
		"match-all glob":    {IDs: []string{"X"}, Environments: []string{"dev"}, Resources: []string{"*"}, Reason: "r"},
	}
	for name, r := range bad {
		if err := riskConfig(r).validate(); err == nil {
			t.Errorf("%s: expected a validation error", name)
		}
	}
	ok := AcceptedRisk{IDs: []string{"X"}, Environments: []string{"dev"}, Apps: []string{"llm-gateway-demo"},
		Resources: []string{"*aws_lb.*"}, Owner: "o", Approved: "2026-12-08", Expires: "2026-12-31", Reason: "r"}
	if err := riskConfig(ok).validate(); err != nil {
		t.Errorf("valid entry rejected: %v", err)
	}
}
