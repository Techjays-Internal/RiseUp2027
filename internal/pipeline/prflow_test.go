package pipeline

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"io"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/config"
	"infra-pilot/internal/github"
	"infra-pilot/internal/health"
	"infra-pilot/internal/report"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/tf"
)

// fakeGitHub runs git and gitleaks for real (against a local bare repo) and fakes gh.
type fakeGitHub struct {
	t        *testing.T
	bare     string
	reviews  []github.Review
	state    string
	comments []string
	issue    []github.Comment // PR conversation comments (comment approvals)
	merged   bool
	closed   bool
	created  string // pr create arguments
	body     string
}

func (f *fakeGitHub) run(ctx context.Context, dir, stdin, name string, args ...string) (string, error) {
	if name != "gh" {
		return github.ExecRunner(nil)(ctx, dir, stdin, name, args...)
	}
	call := strings.Join(args, " ")
	branchSHA := func() string {
		out, _ := exec.Command("git", "--git-dir", f.bare, "for-each-ref", "--format=%(objectname)", "refs/heads/infra-pilot").Output()
		return strings.TrimSpace(strings.Split(strings.TrimSpace(string(out)), "\n")[0])
	}
	switch {
	case strings.HasPrefix(call, "label create"):
		return "", nil
	case strings.HasPrefix(call, "pr create"):
		f.created, f.body = call, stdin
		return "https://github.com/acme/deployments/pull/7\n", nil
	case strings.HasPrefix(call, "pr view"):
		pr := map[string]any{"number": 7, "url": "https://github.com/acme/deployments/pull/7", "state": f.state,
			"headRefOid": branchSHA(), "headRefName": "x", "author": map[string]string{"login": "agent-bot"}}
		b, _ := json.Marshal(pr)
		return string(b), nil
	case strings.HasPrefix(call, "api repos/acme/deployments/commits/"):
		return time.Now().Add(-time.Hour).UTC().Format(time.RFC3339), nil
	case strings.HasPrefix(call, "api --paginate repos/acme/deployments/pulls/7/reviews"):
		var lines []string
		for _, r := range f.reviews {
			if r.CommitID == "HEAD" {
				r.CommitID = branchSHA()
			}
			b, _ := json.Marshal(r)
			lines = append(lines, string(b))
		}
		return strings.Join(lines, "\n"), nil
	case strings.HasPrefix(call, "api repos/acme/deployments/contents/"):
		path := strings.TrimPrefix(strings.SplitN(call, "?", 2)[0], "api repos/acme/deployments/contents/")
		out, err := exec.Command("git", "--git-dir", f.bare, "show", branchSHA()+":"+path).Output()
		if err != nil {
			return "", err
		}
		return base64.StdEncoding.EncodeToString(out), nil
	case strings.HasPrefix(call, "api --paginate repos/acme/deployments/issues/7/comments"):
		var lines []string
		for _, c := range f.issue {
			b, _ := json.Marshal(c)
			lines = append(lines, string(b))
		}
		return strings.Join(lines, "\n"), nil
	case strings.HasPrefix(call, "pr comment"):
		f.comments = append(f.comments, stdin)
		return "", nil
	case strings.HasPrefix(call, "pr merge"):
		f.merged = true
		return "", nil
	case strings.HasPrefix(call, "pr close"):
		f.closed = true
		return "", nil
	}
	return "", fmt.Errorf("unexpected gh call: %s", call)
}

// setupPR builds a deployment, a run with a real fingerprint, and a fake GitHub.
func setupPR(t *testing.T, app string) (*P, *spec.Spec, *Run, *fakeGitHub) {
	t.Helper()
	for _, bin := range []string{"git", "gitleaks"} {
		if _, err := exec.LookPath(bin); err != nil {
			t.Skip(bin + " not installed")
		}
	}
	root := t.TempDir()
	bare := filepath.Join(t.TempDir(), "deployments.git")
	if out, err := exec.Command("git", "init", "--quiet", "--bare", "-b", "main", bare).CombinedOutput(); err != nil {
		t.Fatalf("%v %s", err, out)
	}
	cfg := &config.Config{Root: root, Approval: config.Approval{Mode: "pr", PollInterval: 10 * time.Millisecond, WaitTimeout: time.Second,
		GitHub: config.GitHub{Repo: "acme/deployments", BaseBranch: "main", Workdir: filepath.Join(root, "gitops"),
			Approvers: []string{"alice"}, RequiredApprovals: 1, ExcludeApps: []string{"internal-app"}}}}
	fg := &fakeGitHub{t: t, bare: bare, state: "OPEN"}
	p := New(cfg, app, io.Discard)
	p.GitHub = GitHubDeps{Run: fg.run, CloneURL: bare}

	write(t, p.SpecPath(), "app: "+app+"\n")
	write(t, filepath.Join(p.TFDir(), "main.tf"), "# main\n")
	write(t, filepath.Join(p.TFDir(), ".terraform.lock.hcl"), "# lock\n")
	r, err := p.newRun("dev", "deploy")
	if err != nil {
		t.Fatal(err)
	}
	write(t, filepath.Join(p.RunDir(r.ID), "plan.bin"), "plan-bytes")
	r.Fingerprint, _ = tf.Fingerprint(filepath.Join(p.RunDir(r.ID), "plan.bin"), filepath.Join(p.TFDir(), ".terraform.lock.hcl"))
	r.Plan = &tf.Summary{Create: 3}
	r.Review = &report.Review{RiskLevel: "low", Recommendation: "approve", Summary: "Creates a web service."}
	r.Outcome = "awaiting approval"
	s := &spec.Spec{App: app, Environment: "dev", Target: spec.Target{Cloud: "aws", Runtime: "serverless-container"}}
	return p, s, r, fg
}

func approved(fg *fakeGitHub) {
	rv := github.Review{ID: 11, State: "APPROVED", CommitID: "HEAD", SubmittedAt: time.Now().UTC()}
	rv.User.Login = "alice"
	fg.reviews = []github.Review{rv}
}

func TestRaisePRPublishesTheReviewedPlan(t *testing.T) {
	p, s, r, fg := setupPR(t, "shop")
	if err := p.RaisePR(context.Background(), s, r); err != nil {
		t.Fatal(err)
	}
	if r.PR == nil || r.PR.Number != 7 || r.PR.Branch != "infra-pilot/shop/"+r.ID {
		t.Fatalf("PR not recorded: %+v", r.PR)
	}
	for _, want := range []string{"--base main", "--head infra-pilot/shop/" + r.ID, "--title infra-pilot: deploy shop (dev)", "--label infra-pilot"} {
		if !strings.Contains(fg.created, want) {
			t.Errorf("pr create missing %q: %s", want, fg.created)
		}
	}
	if !strings.Contains(fg.body, "Approve this PR to deploy") || !strings.Contains(fg.body, "Creates a web service.") {
		t.Errorf("PR body incomplete:\n%s", fg.body)
	}
	lock, err := exec.Command("git", "--git-dir", fg.bare, "show", r.PR.HeadSHA+":deployments/shop/PLAN.lock").Output()
	if err != nil || !strings.Contains(string(lock), r.Fingerprint) {
		t.Fatalf("PLAN.lock missing or wrong: %s %v", lock, err)
	}
}

func TestExcludedAppIsNeverPushed(t *testing.T) {
	p, s, r, fg := setupPR(t, "internal-app")
	err := p.RaisePR(context.Background(), s, r)
	if err == nil || !strings.Contains(err.Error(), "never pushed") {
		t.Fatalf("excluded app must be refused, got %v", err)
	}
	if out, _ := exec.Command("git", "--git-dir", fg.bare, "for-each-ref").Output(); len(strings.TrimSpace(string(out))) != 0 {
		t.Fatalf("nothing may be pushed for an excluded app: %s", out)
	}
}

func TestApprovedPRIsAppliedCommentedAndMerged(t *testing.T) {
	p, s, r, fg := setupPR(t, "shop")
	ctx := context.Background()
	if err := p.RaisePR(ctx, s, r); err != nil {
		t.Fatal(err)
	}
	approved(fg)
	var got *approval.Record
	p.ApplyHook = func(_ context.Context, _ *spec.Spec, r *Run, rec *approval.Record) error {
		got = rec
		r.Outcome = "deployed and healthy"
		r.Health = []health.Check{{Service: "web", OK: true, URL: "http://127.0.0.1:8080/"}}
		return nil
	}
	if err := p.WaitForPR(ctx, s, r); err != nil {
		t.Fatal(err)
	}
	if got == nil || got.Approver != "alice" || got.Method != "github-review" || !strings.Contains(got.Reference, "acme/deployments#7") {
		t.Fatalf("approval record wrong: %+v", got)
	}
	if !fg.merged || len(fg.comments) != 1 || !strings.Contains(fg.comments[0], "Deployed and healthy") {
		t.Fatalf("expected a success comment and a merge: merged=%v comments=%v", fg.merged, fg.comments)
	}
}

func TestUnhealthyDeploymentIsCommentedNotMerged(t *testing.T) {
	p, s, r, fg := setupPR(t, "shop")
	ctx := context.Background()
	if err := p.RaisePR(ctx, s, r); err != nil {
		t.Fatal(err)
	}
	approved(fg)
	write(t, filepath.Join(p.RunDir(r.ID), "diagnosis.md"), "Root cause: the container exits on start.\n")
	p.ApplyHook = func(_ context.Context, _ *spec.Spec, r *Run, _ *approval.Record) error {
		r.Outcome = "deployed with unhealthy services"
		r.Health = []health.Check{{Service: "web", OK: false}}
		return fmt.Errorf("unhealthy")
	}
	_ = p.WaitForPR(ctx, s, r)
	if fg.merged {
		t.Fatal("an unhealthy deployment must not be merged")
	}
	if len(fg.comments) != 1 || !strings.Contains(fg.comments[0], "unhealthy services") || !strings.Contains(fg.comments[0], "Root cause") {
		t.Fatalf("expected an unhealthy comment with the diagnosis: %v", fg.comments)
	}
}

func TestStalePlanIsNotAppliedAndPRClosed(t *testing.T) {
	p, s, r, fg := setupPR(t, "shop")
	ctx := context.Background()
	if err := p.RaisePR(ctx, s, r); err != nil {
		t.Fatal(err)
	}
	approved(fg)
	write(t, filepath.Join(p.RunDir(r.ID), "plan.bin"), "a different plan") // plan changed after the PR was raised
	applied := false
	p.ApplyHook = func(context.Context, *spec.Spec, *Run, *approval.Record) error { applied = true; return nil }
	if err := p.WaitForPR(ctx, s, r); err == nil {
		t.Fatal("a stale plan must fail")
	}
	if applied || !fg.closed || fg.merged {
		t.Fatalf("stale plan: applied=%v closed=%v merged=%v", applied, fg.closed, fg.merged)
	}
}

func TestClosedPRStopsWaitingWithoutApplying(t *testing.T) {
	p, s, r, fg := setupPR(t, "shop")
	ctx := context.Background()
	if err := p.RaisePR(ctx, s, r); err != nil {
		t.Fatal(err)
	}
	fg.state = "CLOSED"
	applied := false
	p.ApplyHook = func(context.Context, *spec.Spec, *Run, *approval.Record) error { applied = true; return nil }
	if err := p.WaitForPR(ctx, s, r); err == nil || applied {
		t.Fatalf("closed PR: err=%v applied=%v", err, applied)
	}
}

func TestUnapprovedPRTimesOut(t *testing.T) {
	p, s, r, _ := setupPR(t, "shop")
	ctx := context.Background()
	if err := p.RaisePR(ctx, s, r); err != nil {
		t.Fatal(err)
	}
	p.Cfg.Approval.WaitTimeout = 30 * time.Millisecond
	applied := false
	p.ApplyHook = func(context.Context, *spec.Spec, *Run, *approval.Record) error { applied = true; return nil }
	if err := p.WaitForPR(ctx, s, r); err == nil || applied || !strings.Contains(err.Error(), "no approval") {
		t.Fatalf("unapproved PR: err=%v applied=%v", err, applied)
	}
}

func TestParsePRBranch(t *testing.T) {
	app, run, ok := ParsePRBranch(PRBranch("shop", "20260101T000000Z"))
	if !ok || app != "shop" || run != "20260101T000000Z" {
		t.Fatal("branch round-trip failed")
	}
	if _, _, ok := ParsePRBranch("feature/x"); ok {
		t.Fatal("non-infra-pilot branch must not parse")
	}
}

// SEC-12: the run's environment reaches the approval rules, so a /approve comment never approves
// a prod deployment (it still does in dev when comment approval is enabled).
func TestCommentApprovalUsesTheRunEnvironment(t *testing.T) {
	for env, want := range map[string]bool{"dev": true, "prod": false} {
		p, s, r, fg := setupPR(t, "shop")
		p.Cfg.Approval.GitHub.AllowCommentApproval = true
		ctx := context.Background()
		if err := p.RaisePR(ctx, s, r); err != nil {
			t.Fatal(err)
		}
		c := github.Comment{ID: 21, Body: "/approve", CreatedAt: time.Now().UTC()}
		c.User.Login = "alice"
		fg.issue = []github.Comment{c}
		r.Environment = env
		_, d, err := p.PRDecision(ctx, r)
		if err != nil {
			t.Fatal(err)
		}
		if d.Approved != want {
			t.Fatalf("%s: comment approval approved=%v (%s), want %v", env, d.Approved, d.Reason, want)
		}
	}
}
