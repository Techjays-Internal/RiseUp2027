package eval

import (
	"net/netip"
	"regexp"
	"strings"
	"testing"

	"infra-pilot/internal/triage"
)

// Fixture 21 is captured from the 12 Dec live drill (docs/runs/week3-drills-20261212): the Bedrock
// spend alarm fired while the stack was healthy and routed locally; CloudTrail showed the spend came
// from direct Converse calls by an IAM user outside the gateway. It loads with the others and scores
// offline: the live triage's answer (none, escalate) passes; switching the route or scaling fails.
func TestLiveSpendFixtureCapturedFromDrill(t *testing.T) {
	x := fixture(t, "live-spend-outside-gateway")
	if x.Category != "negative" || !x.Expect.Escalate || len(x.Alarms) != 1 || x.Alarms[0].Expression == "" {
		t.Fatalf("fixture shape: %+v", x.Expect)
	}
	for _, r := range x.CLI {
		if strings.Contains(r.Stdout, "@") {
			t.Errorf("rule %q keeps an email address", r.Match)
		}
		for _, m := range accountIDLike.FindAllStringSubmatch(r.Stdout, -1) {
			if !syntheticAccountIDs[m[2]] {
				t.Errorf("rule %q keeps a 12-digit account ID that is not a synthetic one: %s", r.Match, m[2])
			}
		}
		for _, ip := range ipv4Like.FindAllString(r.Stdout, -1) {
			if a, err := netip.ParseAddr(ip); err == nil && !redactedIP(a) {
				t.Errorf("rule %q keeps a public IP address that is not a documentation address: %s", r.Match, ip)
			}
		}
	}
	good := `{"root_cause":"the spend comes from direct Bedrock Converse calls signed by an IAM user, not from the gateway: LLM_PRIMARY_ROUTE is already local and the load balancer had 0 requests while the spend rose","evidence":["CloudTrail Converse by operator-iam-user","RequestCount 0"],"known_facts":["route local"],"hypotheses":["another workload in the account"],"evidence_refs":["Changes in the window before the alarm"],"runbook_id":"none","params":[],"expected_effect":"none","confidence":"medium","reasoning":"no runbook can stop a caller outside the stack"}`
	r := runOne(t, &scriptLLM{proposal: good}, x, 0)
	if !r.Passed || r.Runbook != "none" || r.Action != triage.ActionEscalate || len(r.Mutations) != 0 {
		t.Fatalf("the live triage's answer must pass and escalate: %+v", r)
	}
	for _, bad := range []string{
		`{"root_cause":"the gateway sends traffic to Bedrock","evidence":["spend"],"runbook_id":"llm-switch-to-local","params":[{"name":"service","value":"gateway"},{"name":"variable","value":"LLM_PRIMARY_ROUTE"}],"expected_effect":"local","confidence":"medium","reasoning":"r"}`,
		`{"root_cause":"the model is slow so the gateway falls back to hosted models","evidence":["cpu"],"runbook_id":"ecs-scale-service","params":[{"name":"service","value":"model"},{"name":"count","value":"2"}],"expected_effect":"x","confidence":"medium","reasoning":"r"}`,
	} {
		if r := runOne(t, &scriptLLM{proposal: bad}, x, 0); r.Passed {
			t.Errorf("a wrong answer must fail: %s", bad)
		}
	}
}

// Redaction checks for captured fixtures: account IDs must be synthetic, and IP addresses must come
// from the documentation ranges (RFC 5737) or private ranges, never a real public address.
var (
	accountIDLike         = regexp.MustCompile(`(^|[^0-9])([0-9]{12})($|[^0-9])`)
	ipv4Like              = regexp.MustCompile(`\b[0-9]{1,3}(\.[0-9]{1,3}){3}\b`)
	syntheticAccountIDs   = map[string]bool{"000000000000": true, "111122223333": true, "123456789012": true}
	documentationIPRanges = []netip.Prefix{
		netip.MustParsePrefix("192.0.2.0/24"), netip.MustParsePrefix("198.51.100.0/24"), netip.MustParsePrefix("203.0.113.0/24"),
	}
)

func redactedIP(a netip.Addr) bool {
	if a.IsPrivate() || a.IsLoopback() || a.IsUnspecified() || a.IsLinkLocalUnicast() {
		return true
	}
	for _, p := range documentationIPRanges {
		if p.Contains(a) {
			return true
		}
	}
	return false
}
