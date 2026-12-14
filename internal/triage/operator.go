package triage

import (
	"fmt"
	"strconv"
	"strings"

	"infra-pilot/internal/health"
)

// UnreachableDetail labels a check that failed only because the operator's IP is not allowed.
const UnreachableDetail = "unreachable from operator (IP not allowed)"

// markUnreachable marks the failed URL checks as unreachable from the operator when the
// preflight found the operator's IP outside the stack's operator_cidrs, and returns their
// names. A check whose running count is short (1/2, 0/1) is a real failure and stays one.
func (t *Triage) markUnreachable(checks []health.Check) []string {
	if t.Operator == nil || !t.Operator.Blocked() {
		return nil
	}
	for i := range checks {
		c := &checks[i]
		if c.OK || c.Skipped || c.Unreachable || c.URL == "" || shortRunning(c.Running) {
			continue
		}
		c.Unreachable = true
		c.Detail = UnreachableDetail + ": " + c.Detail
	}
	return unreachableNames(checks)
}

// unreachableNames lists the checks marked unreachable, e.g. "gateway (serverless-container)".
func unreachableNames(checks []health.Check) []string {
	var out []string
	for _, c := range checks {
		if c.Unreachable {
			out = append(out, fmt.Sprintf("%s (%s)", c.Service, c.Runtime))
		}
	}
	return out
}

func unreachableReason(names []string) string {
	return fmt.Sprintf("%d check(s) are %s: %s. Your public IP is not in the stack's operator_cidrs (it changed since the deploy), so the checks cannot reach the load balancer; this is not a service fault: redeploy or update operator_cidrs, then re-run the checks",
		len(names), UnreachableDetail, strings.Join(names, ", "))
}

// shortRunning: "running/desired" with fewer running than desired.
func shortRunning(s string) bool {
	a, b, ok := strings.Cut(s, "/")
	if !ok {
		return false
	}
	r, err1 := strconv.Atoi(strings.TrimSpace(a))
	d, err2 := strconv.Atoi(strings.TrimSpace(b))
	return err1 == nil && err2 == nil && r < d
}

// SpendAttributionNote is added to the evidence of a Bedrock spend alarm (12 Dec 2026 drill 2a,
// finding F5).
const SpendAttributionNote = "This alarm cannot tell callers apart. It is computed from AWS/Bedrock token metrics, which are per model and " +
	"account-wide: the gateway's calls and direct Bedrock calls by any other identity in the account (an evaluation run, a notebook, " +
	"another stack) add up in the same metric. Attribute the spend before acting: CloudTrail bedrock InvokeModel/Converse events by " +
	"caller (the gateway calls with its ECS task role; a human IAM user or another role is a direct caller) and the gateway's own " +
	"traffic (load balancer RequestCount, gateway logs). Scaling or switching the gateway does not reduce spend that does not pass through it."

// spendAlarm reports whether an alarm is a Bedrock spend/token alarm.
func spendAlarm(as []Alert) bool {
	for _, a := range as {
		n := strings.ToLower(a.Name)
		if a.Namespace == "AWS/Bedrock" || strings.Contains(a.Expression, "AWS/Bedrock") ||
			(strings.Contains(n, "bedrock") && strings.Contains(n, "spend")) {
			return true
		}
	}
	return false
}
