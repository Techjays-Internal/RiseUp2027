package github

import (
	"context"
	"fmt"
	"slices"
	"sort"
	"strings"
	"time"
)

// Rules are the approval requirements for a pull request.
type Rules struct {
	Approvers            []string // logins or "org/team"
	Required             int
	AllowCommentApproval bool
	// Environment of the deployment. Comment approvals never count in prod (prod, production,
	// prod-*): there only a GitHub review on the head commit approves (SEC-12).
	Environment string
}

// prodEnvironment reports whether env is a production environment.
func prodEnvironment(env string) bool {
	e := strings.ToLower(strings.TrimSpace(env))
	return e == "prod" || e == "production" || strings.HasPrefix(e, "prod-") || strings.HasPrefix(e, "prod_")
}

// Approval is one counted approval.
type Approval struct {
	Login     string    `json:"login"`
	Method    string    `json:"method"` // review | comment
	Reference string    `json:"reference"`
	At        time.Time `json:"at"`
}

// Decision is the outcome of evaluating a pull request.
type Decision struct {
	Approved  bool       `json:"approved"`
	Approvals []Approval `json:"approvals"`
	Reason    string     `json:"reason"`
	// Ignored records approvals that were given but do not count (self-approval by the PR
	// author, comment approvals in prod), so the audit trail shows them explicitly.
	Ignored []string `json:"ignored,omitempty"`
}

// Facts is everything needed to decide, gathered from GitHub.
type Facts struct {
	PR         PR
	HeadTime   time.Time // committer time of the head commit
	Reviews    []Review
	Comments   []Comment
	LockOK     bool // PLAN.lock at head matches the plan the agent will apply
	IsApprover func(login string) bool
}

// Decide applies the approval rules. It is pure, so every rule is unit-testable.
func Decide(f Facts, r Rules) Decision {
	if f.PR.State != "" && f.PR.State != "OPEN" {
		return Decision{Reason: "pull request is " + strings.ToLower(f.PR.State)}
	}
	if !f.LockOK {
		return Decision{Reason: "PLAN.lock at the PR head does not match the reviewed plan"}
	}
	author := strings.ToLower(f.PR.Author.Login)

	// GitHub semantics: a reviewer's latest APPROVED / CHANGES_REQUESTED / DISMISSED review is their state.
	reviews := append([]Review(nil), f.Reviews...)
	sort.SliceStable(reviews, func(i, j int) bool { return reviews[i].SubmittedAt.Before(reviews[j].SubmittedAt) })
	latest := map[string]Review{}
	for _, rv := range reviews {
		if rv.State == "COMMENTED" {
			continue
		}
		latest[strings.ToLower(rv.User.Login)] = rv
	}
	var blockers []string
	approvals := map[string]Approval{}
	for login, rv := range latest {
		if !f.IsApprover(login) {
			continue
		}
		switch rv.State {
		case "CHANGES_REQUESTED":
			blockers = append(blockers, login)
		case "APPROVED":
			if login == author || rv.CommitID != f.PR.HeadSHA {
				continue // authors cannot approve; approvals of older commits do not count
			}
			approvals[login] = Approval{Login: login, Method: "review", Reference: fmt.Sprintf("review:%d", rv.ID), At: rv.SubmittedAt}
		}
	}
	if len(blockers) > 0 {
		sort.Strings(blockers)
		return Decision{Reason: "changes requested by " + strings.Join(blockers, ", ")}
	}
	var ignored []string
	if r.AllowCommentApproval {
		for _, c := range f.Comments {
			login := strings.ToLower(c.User.Login)
			if _, done := approvals[login]; done || !f.IsApprover(login) || !isApproveComment(c.Body) {
				continue
			}
			if login == author {
				ignored = append(ignored, fmt.Sprintf("comment:%d /approve by the pull request author %s (self-approval does not count)", c.ID, login))
				continue
			}
			if prodEnvironment(r.Environment) {
				ignored = append(ignored, fmt.Sprintf("comment:%d /approve by %s (comment approvals do not count in %s; submit a review)", c.ID, login, r.Environment))
				continue
			}
			if !f.HeadTime.IsZero() && !c.CreatedAt.After(f.HeadTime) {
				continue // must be given after the latest commit
			}
			approvals[login] = Approval{Login: login, Method: "comment", Reference: fmt.Sprintf("comment:%d", c.ID), At: c.CreatedAt}
		}
	}
	d := Decision{Ignored: ignored}
	for _, a := range approvals {
		d.Approvals = append(d.Approvals, a)
	}
	sort.Slice(d.Approvals, func(i, j int) bool { return d.Approvals[i].At.Before(d.Approvals[j].At) })
	required := max(r.Required, 1)
	if len(d.Approvals) >= required {
		d.Approved = true
		d.Reason = fmt.Sprintf("approved by %s", logins(d.Approvals))
		return d
	}
	d.Reason = fmt.Sprintf("waiting for approval: %d of %d", len(d.Approvals), required)
	return d
}

func isApproveComment(body string) bool {
	for _, line := range strings.Split(body, "\n") {
		if strings.EqualFold(strings.TrimSpace(line), "/approve") {
			return true
		}
	}
	return false
}

func logins(as []Approval) string {
	var out []string
	for _, a := range as {
		out = append(out, a.Login+" ("+a.Method+")")
	}
	return strings.Join(out, ", ")
}

// ApproverFunc resolves configured approvers (logins and org/team slugs) for a client.
func (c *Client) ApproverFunc(ctx context.Context, approvers []string) func(string) bool {
	var users []string
	var teams [][2]string
	for _, a := range approvers {
		if org, team, ok := strings.Cut(a, "/"); ok {
			teams = append(teams, [2]string{org, team})
		} else {
			users = append(users, strings.ToLower(a))
		}
	}
	cache := map[string]bool{}
	return func(login string) bool {
		login = strings.ToLower(login)
		if slices.Contains(users, login) {
			return true
		}
		if v, ok := cache[login]; ok {
			return v
		}
		ok := false
		for _, t := range teams {
			if c.TeamMember(ctx, t[0], t[1], login) {
				ok = true
				break
			}
		}
		cache[login] = ok
		return ok
	}
}
