package triage

import (
	"regexp"

	"infra-pilot/internal/remediate"
)

// Personal data in evidence (12 Dec 2026 live drills, finding F8): gateway access logs and
// CloudTrail carried the operator's public IP, and CloudTrail actors carried the IAM user's email.
// Neither is needed for a root cause: "an IAM user (human) called bedrock:Converse directly"
// is. Everything sent to the AI or written to evidence.md, investigation.md and handoff.md goes
// through Private: emails become <redacted-email> (remediate.Redact, so an ARN keeps its
// user/ or assumed-role/ part), the operator's addresses become <operator-ip>, and the IPv4
// source addresses of CloudTrail events become <source-ip> (AWS service callers such as
// ecs.amazonaws.com stay).

// OperatorIPMask replaces the operator's public addresses.
const OperatorIPMask = "<operator-ip>"

var sourceIPRe = regexp.MustCompile(`("?[sS]ource(?:IPAddress|IpAddress|_ip_address)"?\s*[:=]\s*"?)(\d{1,3}(?:\.\d{1,3}){3})`)

// MaskPersonal removes emails, the given operator addresses and CloudTrail source IPv4 addresses.
func MaskPersonal(s string, operatorIPs []string) string {
	s = remediate.Redact(s)
	for _, ip := range operatorIPs {
		if ip == "" {
			continue
		}
		// whole address only: 203.0.113.7 must not match inside 203.0.113.70
		rx := regexp.MustCompile(`(^|[^0-9.])` + regexp.QuoteMeta(ip) + `($|[^0-9]|\.[^0-9]|\.$)`)
		for rx.MatchString(s) {
			s = rx.ReplaceAllString(s, "${1}"+OperatorIPMask+"${2}")
		}
	}
	return sourceIPRe.ReplaceAllString(s, "${1}<source-ip>")
}

// private applies MaskPersonal with this triage's operator addresses.
func (t *Triage) private(s string) string {
	var ips []string
	if t.Operator != nil {
		ips = t.Operator.IPs()
	}
	return MaskPersonal(s, ips)
}
