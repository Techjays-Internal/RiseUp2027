package github

import (
	"context"
	"fmt"
	"strings"
	"testing"
	"time"
)

var t0 = time.Date(2026, 12, 3, 10, 0, 0, 0, time.UTC)

func review(login, state, commit string, at time.Duration, id int64) Review {
	r := Review{ID: id, State: state, CommitID: commit, SubmittedAt: t0.Add(at)}
	r.User.Login = login
	return r
}

func comment(login, body string, at time.Duration) Comment {
	c := Comment{ID: 7, Body: body, CreatedAt: t0.Add(at)}
	c.User.Login = login
	return c
}

func facts(reviews []Review, comments []Comment) Facts {
	pr := PR{Number: 1, State: "OPEN", HeadSHA: "head"}
	pr.Author.Login = "agent-bot"
	return Facts{PR: pr, HeadTime: t0, Reviews: reviews, Comments: comments, LockOK: true,
		IsApprover: func(l string) bool { return l == "alice" || l == "bob" || l == "agent-bot" }}
}

func TestDecide(t *testing.T) {
	one := Rules{Approvers: []string{"alice", "bob"}, Required: 1}
	two := Rules{Approvers: []string{"alice", "bob"}, Required: 2}
	cases := []struct {
		name  string
		f     Facts
		rules Rules
		want  bool
		why   string
	}{
		{"approved by an approver on head", facts([]Review{review("alice", "APPROVED", "head", time.Minute, 1)}, nil), one, true, "alice"},
		{"author cannot approve", facts([]Review{review("agent-bot", "APPROVED", "head", time.Minute, 1)}, nil), one, false, "0 of 1"},
		{"non-approver does not count", facts([]Review{review("mallory", "APPROVED", "head", time.Minute, 1)}, nil), one, false, "0 of 1"},
		{"approval of an older commit does not count", facts([]Review{review("alice", "APPROVED", "old", time.Minute, 1)}, nil), one, false, "0 of 1"},
		{"changes requested blocks", facts([]Review{review("alice", "APPROVED", "head", time.Minute, 1), review("bob", "CHANGES_REQUESTED", "head", 2*time.Minute, 2)}, nil), one, false, "changes requested by bob"},
		{"later approval replaces changes requested", facts([]Review{review("bob", "CHANGES_REQUESTED", "head", time.Minute, 1), review("bob", "APPROVED", "head", 2*time.Minute, 2)}, nil), one, true, "bob"},
		{"two approvals required, one given", facts([]Review{review("alice", "APPROVED", "head", time.Minute, 1)}, nil), two, false, "1 of 2"},
		{"two approvals required, two given", facts([]Review{review("alice", "APPROVED", "head", time.Minute, 1), review("bob", "APPROVED", "head", 2*time.Minute, 2)}, nil), two, true, "alice"},
		{"comment approval ignored unless enabled", facts(nil, []Comment{comment("alice", "/approve", time.Minute)}), one, false, "0 of 1"},
		{"comment approval when enabled", facts(nil, []Comment{comment("alice", "looks good\n/approve", time.Minute)}), Rules{Approvers: one.Approvers, Required: 1, AllowCommentApproval: true}, true, "comment"},
		{"comment before the latest commit does not count", facts(nil, []Comment{comment("alice", "/approve", -time.Minute)}), Rules{Approvers: one.Approvers, Required: 1, AllowCommentApproval: true}, false, "0 of 1"},
		{"comment from a non-approver does not count", facts(nil, []Comment{comment("mallory", "/approve", time.Minute)}), Rules{Approvers: one.Approvers, Required: 1, AllowCommentApproval: true}, false, "0 of 1"},
		// SEC-12 (audit 2026-12-14): no self-approval by comment, no comment approval in prod
		{"comment from the PR author does not count", facts(nil, []Comment{comment("agent-bot", "/approve", time.Minute)}), Rules{Approvers: one.Approvers, Required: 1, AllowCommentApproval: true}, false, "0 of 1"},
		{"comment approval refused in prod", facts(nil, []Comment{comment("alice", "/approve", time.Minute)}), Rules{Approvers: one.Approvers, Required: 1, AllowCommentApproval: true, Environment: "prod"}, false, "0 of 1"},
		{"comment approval refused in production", facts(nil, []Comment{comment("alice", "/approve", time.Minute)}), Rules{Approvers: one.Approvers, Required: 1, AllowCommentApproval: true, Environment: "Production"}, false, "0 of 1"},
		{"comment approval refused in prod-eu", facts(nil, []Comment{comment("alice", "/approve", time.Minute)}), Rules{Approvers: one.Approvers, Required: 1, AllowCommentApproval: true, Environment: "prod-eu"}, false, "0 of 1"},
		{"comment approval still allowed in staging", facts(nil, []Comment{comment("alice", "/approve", time.Minute)}), Rules{Approvers: one.Approvers, Required: 1, AllowCommentApproval: true, Environment: "staging"}, true, "comment"},
		{"review approval still counts in prod", facts([]Review{review("alice", "APPROVED", "head", time.Minute, 1)}, nil), Rules{Approvers: one.Approvers, Required: 1, AllowCommentApproval: true, Environment: "prod"}, true, "review"},
	}
	for _, c := range cases {
		d := Decide(c.f, c.rules)
		if d.Approved != c.want || !strings.Contains(d.Reason, c.why) {
			t.Errorf("%s: approved=%v reason=%q, want approved=%v containing %q", c.name, d.Approved, d.Reason, c.want, c.why)
		}
	}
	self := Decide(facts(nil, []Comment{comment("agent-bot", "/approve", time.Minute)}), Rules{Required: 1, AllowCommentApproval: true})
	if len(self.Ignored) != 1 || !strings.Contains(self.Ignored[0], "self-approval") {
		t.Errorf("a self-approval must be recorded as ignored: %+v", self)
	}
	inProd := Decide(facts(nil, []Comment{comment("alice", "/approve", time.Minute)}), Rules{Required: 1, AllowCommentApproval: true, Environment: "prod"})
	if len(inProd.Ignored) != 1 || !strings.Contains(inProd.Ignored[0], "prod") {
		t.Errorf("a prod comment approval must be recorded as ignored: %+v", inProd)
	}
	f := facts([]Review{review("alice", "APPROVED", "head", time.Minute, 1)}, nil)
	f.LockOK = false
	if d := Decide(f, one); d.Approved {
		t.Error("a PLAN.lock mismatch must never be approved")
	}
	f.LockOK, f.PR.State = true, "CLOSED"
	if d := Decide(f, one); d.Approved {
		t.Error("a closed pull request must never be approved")
	}
}

// fakeGH answers gh invocations from a table keyed by the joined arguments' prefix.
type fakeGH struct {
	responses map[string]string
	calls     []string
}

func (f *fakeGH) run(_ context.Context, _ string, stdin string, name string, args ...string) (string, error) {
	call := name + " " + strings.Join(args, " ")
	f.calls = append(f.calls, call)
	for prefix, out := range f.responses {
		if strings.HasPrefix(call, prefix) {
			return out, nil
		}
	}
	return "", fmt.Errorf("unexpected call: %s", call)
}

func TestTeamMembershipCountsAsApprover(t *testing.T) {
	fg := &fakeGH{responses: map[string]string{
		"gh api orgs/acme/teams/platform/memberships/carol": "active\n",
	}}
	c := &Client{Repo: "acme/deployments", Run: fg.run}
	is := c.ApproverFunc(context.Background(), []string{"alice", "acme/platform"})
	if !is("Alice") || !is("carol") {
		t.Fatal("direct login and team member must both be approvers")
	}
	if is("mallory") {
		t.Fatal("non-member must not be an approver")
	}
}

func TestReviewsParsing(t *testing.T) {
	fg := &fakeGH{responses: map[string]string{
		"gh api --paginate repos/acme/deployments/pulls/5/reviews": `{"id":1,"state":"APPROVED","commit_id":"abc","user":{"login":"alice"},"submitted_at":"2026-12-03T10:00:00Z"}
{"id":2,"state":"COMMENTED","commit_id":"abc","user":{"login":"bob"},"submitted_at":"2026-12-03T10:01:00Z"}`,
	}}
	c := &Client{Repo: "acme/deployments", Run: fg.run}
	rs, err := c.Reviews(context.Background(), 5)
	if err != nil || len(rs) != 2 || rs[0].User.Login != "alice" || rs[0].CommitID != "abc" {
		t.Fatalf("reviews = %+v, err %v", rs, err)
	}
}
