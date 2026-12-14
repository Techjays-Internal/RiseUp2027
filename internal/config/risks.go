package config

import (
	"fmt"
	"regexp"
	"slices"
	"strings"
	"time"
)

// RiskDateLayout is the date format of accepted_risks[].approved and accepted_risks[].expires.
const RiskDateLayout = "2006-01-02"

// AcceptedRisk is one entry of the risk-acceptance register (accepted_risks). A finding is accepted
// only when every scope matches: its ID, the run's environment, the app (when apps is set), the
// finding's resource address (when resources is set), and the entry has not expired.
type AcceptedRisk struct {
	IDs          []string `yaml:"ids"`
	Environments []string `yaml:"environments"`
	// Apps limits the entry to these applications (deploy.yaml app). Empty = every app.
	// A run whose app is unknown never matches an app-scoped entry (fail closed).
	Apps []string `yaml:"apps"`
	// Resources limits the entry to findings whose resource address matches one of these globs
	// ("*" matches any run of characters, e.g. "*aws_lb.*"). Empty = any resource. A finding
	// without a resource address never matches a resource-scoped entry.
	Resources []string `yaml:"resources"`
	// Owner is the person accountable for the exception.
	Owner string `yaml:"owner"`
	// Approved is the date the exception was approved (YYYY-MM-DD).
	Approved string `yaml:"approved"`
	// Expires is the last day the exception applies (YYYY-MM-DD, inclusive, UTC). After it the entry
	// stops applying: the finding blocks again and the report names the expired entry.
	Expires string `yaml:"expires"`
	Reason  string `yaml:"reason"`
}

// RiskQuery describes one finding to match against the register.
type RiskQuery struct {
	ID       string
	Env      string
	App      string
	Resource string
	Now      time.Time // zero = time.Now()
}

// Accepted returns the reason a finding is accepted in env, or "" if it is not. It does not know the
// app or resource, so app- or resource-scoped entries never match; use AcceptedFor in the gates.
func (c *Config) Accepted(id, env string) string {
	reason, _ := c.AcceptedFor(RiskQuery{ID: id, Env: env})
	return reason
}

// AcceptedFor returns the reason the finding is accepted, or "". When the finding is not accepted but
// an entry would have matched except for its expiry, expired describes that entry so the report can
// say why an earlier exception no longer applies.
func (c *Config) AcceptedFor(q RiskQuery) (reason, expired string) {
	now := q.Now
	if now.IsZero() {
		now = time.Now()
	}
	for i, r := range c.AcceptedRisks {
		if !r.scopeMatches(q) {
			continue
		}
		if r.ExpiredAt(now) {
			if expired == "" {
				expired = fmt.Sprintf("accepted_risks[%d] (owner %s) expired on %s", i, ownerOrUnknown(r.Owner), r.Expires)
			}
			continue
		}
		return r.Reason, ""
	}
	return "", expired
}

// ExpiredRisks lists the register entries that no longer apply at now (warned at the start of
// plan, deploy and destroy).
func (c *Config) ExpiredRisks(now time.Time) []string {
	var out []string
	for i, r := range c.AcceptedRisks {
		if r.ExpiredAt(now) {
			out = append(out, fmt.Sprintf("accepted_risks[%d] %v (owner %s) expired on %s", i, r.IDs, ownerOrUnknown(r.Owner), r.Expires))
		}
	}
	return out
}

// ExpiredAt reports whether the entry's expiry date has passed (the expiry day itself still applies).
func (r AcceptedRisk) ExpiredAt(now time.Time) bool {
	if r.Expires == "" {
		return false
	}
	d, err := time.Parse(RiskDateLayout, r.Expires)
	if err != nil {
		return true // validate rejects this; fail closed if it is ever reached
	}
	return !now.UTC().Before(d.AddDate(0, 0, 1))
}

func (r AcceptedRisk) scopeMatches(q RiskQuery) bool {
	if !slices.Contains(r.IDs, q.ID) || !slices.Contains(r.Environments, q.Env) {
		return false
	}
	if len(r.Apps) > 0 && (q.App == "" || !slices.Contains(r.Apps, q.App)) {
		return false
	}
	if len(r.Resources) > 0 {
		if q.Resource == "" {
			return false
		}
		return slices.ContainsFunc(r.Resources, func(g string) bool { return globMatch(g, q.Resource) })
	}
	return true
}

// globMatch matches s against a pattern in which "*" stands for any run of characters (including
// dots and brackets, which appear in Terraform addresses such as module.alb.x["0.0.0.0/0"]).
func globMatch(pattern, s string) bool {
	rx := "^" + strings.ReplaceAll(regexp.QuoteMeta(pattern), `\*`, ".*") + "$"
	ok, err := regexp.MatchString(rx, s)
	return err == nil && ok
}

func ownerOrUnknown(o string) string {
	if o == "" {
		return "unknown"
	}
	return o
}

var riskAppRx = regexp.MustCompile(`^[a-z0-9][a-z0-9-]*$`)

// validateRisks checks the register's shape. Environments are checked in validateEnvironments.
func (c *Config) validateRisks() error {
	for i, r := range c.AcceptedRisks {
		if len(r.IDs) == 0 || len(r.Environments) == 0 || r.Reason == "" {
			return fmt.Errorf("accepted_risks[%d]: ids, environments and reason are all required", i)
		}
		for _, a := range r.Apps {
			if !riskAppRx.MatchString(a) {
				return fmt.Errorf("accepted_risks[%d]: invalid app %q (lowercase letters, digits and hyphens)", i, a)
			}
		}
		for _, g := range r.Resources {
			if strings.TrimSpace(g) == "" || strings.Trim(g, "*") == "" {
				return fmt.Errorf("accepted_risks[%d]: resource glob %q matches everything; omit resources instead", i, g)
			}
		}
		var approved, expires time.Time
		var err error
		if r.Approved != "" {
			if approved, err = time.Parse(RiskDateLayout, r.Approved); err != nil {
				return fmt.Errorf("accepted_risks[%d]: approved %q is not a YYYY-MM-DD date", i, r.Approved)
			}
		}
		if r.Expires != "" {
			if expires, err = time.Parse(RiskDateLayout, r.Expires); err != nil {
				return fmt.Errorf("accepted_risks[%d]: expires %q is not a YYYY-MM-DD date", i, r.Expires)
			}
			if r.Owner == "" {
				return fmt.Errorf("accepted_risks[%d]: an entry with an expiry needs an owner to renew or remove it", i)
			}
		}
		if !approved.IsZero() && !expires.IsZero() && expires.Before(approved) {
			return fmt.Errorf("accepted_risks[%d]: expires %s is before approved %s", i, r.Expires, r.Approved)
		}
	}
	return nil
}
