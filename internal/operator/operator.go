// Package operator answers "can this machine reach the stack's load balancer at all?".
//
// Stacks that expose a dev endpoint allow only the operator CIDRs captured at deploy time
// (Terraform variable operator_cidrs, root output operator_cidrs). When the operator's public IP
// changes (a new network, a DHCP lease overnight), every check through the load balancer times out
// although the service is healthy. The 12 Dec 2026 live drills hard-stopped a runbook for exactly
// that. Check compares this machine's egress IP, found the same way the deploy finds it
// (checkip.amazonaws.com), with the allowed CIDRs, so triage and watch can tell "unreachable from
// the operator" apart from "service unhealthy".
package operator

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"strings"
	"time"
)

// CheckIPURL is the egress-IP service the deploy also uses for the EKS public API allow-list.
var CheckIPURL = "https://checkip.amazonaws.com"

// EnvCIDRs is the variable the deploy reads operator_cidrs from (fallback source).
const EnvCIDRs = "TF_VAR_operator_cidrs"

// EgressIP returns this machine's public IPv4 address as seen from the internet.
func EgressIP(ctx context.Context) (string, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, CheckIPURL, nil)
	if err != nil {
		return "", err
	}
	resp, err := (&http.Client{Timeout: 5 * time.Second}).Do(req)
	if err != nil {
		return "", err
	}
	defer resp.Body.Close()
	b, _ := io.ReadAll(io.LimitReader(resp.Body, 64))
	ip := net.ParseIP(strings.TrimSpace(string(b)))
	if ip == nil || ip.To4() == nil {
		return "", fmt.Errorf("%s returned no IPv4 address", CheckIPURL)
	}
	return ip.String(), nil
}

// ParseCIDRs reads operator_cidrs from a Terraform output value or the TF_VAR string: a JSON list
// of strings (["203.0.113.7/32"]). Anything else yields nil.
func ParseCIDRs(raw string) []string {
	var xs []string
	if json.Unmarshal([]byte(strings.TrimSpace(raw)), &xs) != nil {
		return nil
	}
	var out []string
	for _, x := range xs {
		if x = strings.TrimSpace(x); x != "" {
			out = append(out, x)
		}
	}
	return out
}

// Access is the result of the preflight. The IP is for the operator's own terminal and for
// masking: it is never written to evidence, prompts or handoffs.
type Access struct {
	IP     string   `json:"-"`
	CIDRs  []string `json:"-"`
	Source string   `json:"source,omitempty"` // where the CIDRs came from
	// Known: both the egress IP and the allowed CIDRs are known, so Allowed means something.
	Known   bool   `json:"known"`
	Allowed bool   `json:"allowed"`
	Note    string `json:"note,omitempty"` // why it is unknown
}

// Check compares the egress IP (lookup; nil = EgressIP) with the allowed CIDRs. No CIDRs means the
// stack has no operator allow-list (or it is unknown): nothing to report.
func Check(ctx context.Context, cidrs []string, source string, lookup func(context.Context) (string, error)) Access {
	a := Access{CIDRs: cidrs, Source: source}
	if len(cidrs) == 0 {
		a.Note = "no operator_cidrs known for this stack (no output operator_cidrs, no " + EnvCIDRs + ")"
		return a
	}
	if lookup == nil {
		lookup = EgressIP
	}
	ip, err := lookup(ctx)
	if err != nil {
		a.Note = "could not detect this machine's public IP: " + err.Error()
		return a
	}
	a.IP, a.Known, a.Allowed = ip, true, Contains(cidrs, ip)
	return a
}

// Contains reports whether ip is inside one of the CIDRs (a bare address counts as /32).
func Contains(cidrs []string, ip string) bool {
	addr := net.ParseIP(ip)
	if addr == nil {
		return false
	}
	for _, c := range cidrs {
		if !strings.Contains(c, "/") {
			if x := net.ParseIP(c); x != nil && x.Equal(addr) {
				return true
			}
			continue
		}
		if _, n, err := net.ParseCIDR(c); err == nil && n.Contains(addr) {
			return true
		}
	}
	return false
}

// Blocked reports that the operator's current IP is known NOT to be allowed by the stack.
func (a Access) Blocked() bool { return a.Known && !a.Allowed }

// Message is the line shown to the operator when Blocked (it names the IP: terminal only).
func (a Access) Message() string {
	return fmt.Sprintf("checks will fail because your IP changed: this machine's public IP %s is not in the stack's operator_cidrs (%s, from %s): redeploy or update operator_cidrs",
		a.IP, strings.Join(a.CIDRs, ", "), a.Source)
}

// Summary is the same finding without any address, for records and the AI.
func (a Access) Summary() string {
	if !a.Blocked() {
		return ""
	}
	return "the machine running the checks is not in the stack's allowed operator CIDRs (operator_cidrs from " + a.Source +
		"): checks through the load balancer cannot reach it, which is not a service fault; redeploy or update operator_cidrs"
}

// IPs are the addresses to mask in anything sent to the AI or written to records: the egress IP
// and every single-host CIDR of the allow-list.
func (a Access) IPs() []string {
	var out []string
	add := func(s string) {
		if net.ParseIP(s) != nil {
			out = append(out, s)
		}
	}
	add(a.IP)
	for _, c := range a.CIDRs {
		if ip, n, err := net.ParseCIDR(c); err == nil {
			if ones, bits := n.Mask.Size(); ones == bits {
				add(ip.String())
			}
		} else {
			add(c)
		}
	}
	return out
}
