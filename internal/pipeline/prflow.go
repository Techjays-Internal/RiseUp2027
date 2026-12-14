package pipeline

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/github"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/tf"
)

// PRLabel marks pull requests raised by infra-pilot.
const PRLabel = "infra-pilot"

// PRRecord links a run to its pull request.
type PRRecord struct {
	Repo     string    `json:"repo"`
	Number   int       `json:"number"`
	URL      string    `json:"url"`
	Branch   string    `json:"branch"`
	HeadSHA  string    `json:"head_sha"`
	Raised   time.Time `json:"raised"`
	State    string    `json:"state,omitempty"`
	Decision string    `json:"decision,omitempty"`
}

// GitHubDeps lets tests replace the git/gh runner and the clone URL.
type GitHubDeps struct {
	Run      github.Runner
	CloneURL string
}

// PlanLock is committed with every PR; approval only counts while it matches the plan.
type PlanLock struct {
	App             string `json:"app"`
	Environment     string `json:"environment"`
	RunID           string `json:"run_id"`
	PlanFingerprint string `json:"plan_fingerprint"`
	Tool            string `json:"tool"`
}

// ToolVersion is stamped into PLAN.lock (set by the CLI).
var ToolVersion = "dev"

func (p *P) runner() github.Runner {
	if p.GitHub.Run != nil {
		return p.GitHub.Run
	}
	var env []string
	if te := p.Cfg.Approval.GitHub.TokenEnv; te != "" {
		if v := os.Getenv(te); v != "" {
			env = append(env, "GH_TOKEN="+v)
		}
	}
	return github.ExecRunner(env)
}

// GitHubClient returns the client for the deployments repository.
func (p *P) GitHubClient() *github.Client {
	return &github.Client{Repo: p.Cfg.Approval.GitHub.Repo, Run: p.runner()}
}

func (p *P) gitRepo() *github.Repo {
	url := p.GitHub.CloneURL
	if url == "" {
		url = "https://github.com/" + p.Cfg.Approval.GitHub.Repo + ".git"
	}
	return &github.Repo{Dir: p.Cfg.GitOpsDir(), CloneURL: url, Base: p.Cfg.Approval.GitHub.BaseBranch, Run: p.runner()}
}

// PRBranch is the branch name for a run; ParsePRBranch reverses it.
func PRBranch(app, runID string) string { return "infra-pilot/" + app + "/" + runID }

func ParsePRBranch(branch string) (app, runID string, ok bool) {
	parts := strings.Split(branch, "/")
	if len(parts) != 3 || parts[0] != "infra-pilot" || parts[1] == "" || parts[2] == "" {
		return "", "", false
	}
	return parts[1], parts[2], true
}

// RaisePR publishes the reviewed plan as a pull request in the deployments repository.
func (p *P) RaisePR(ctx context.Context, s *spec.Spec, r *Run) error {
	gh := p.Cfg.Approval.GitHub
	if p.Cfg.Excluded(p.App) {
		return fmt.Errorf("%s is excluded from GitHub (approval.github.exclude_apps): internal repositories are never pushed; approve it in the terminal instead", p.App)
	}
	if r.Gates != nil && r.Gates.Blocked {
		return errors.New("the plan is blocked by the checks; nothing was pushed")
	}
	repo := p.gitRepo()
	branch := PRBranch(p.App, r.ID)
	if err := repo.Ensure(ctx); err != nil {
		return err
	}
	if err := repo.StartBranch(ctx, branch); err != nil {
		return err
	}
	if _, err := repo.Sync(p.DeployDir(), p.App); err != nil {
		return err
	}
	review := p.PRMarkdown(r, s)
	lock, _ := json.MarshalIndent(PlanLock{App: p.App, Environment: s.Environment, RunID: r.ID, PlanFingerprint: r.Fingerprint, Tool: "infra-pilot " + ToolVersion}, "", "  ")
	if err := repo.Write(p.App, filepath.Join("review", "README.md"), []byte(review)); err != nil {
		return err
	}
	if err := repo.Write(p.App, "PLAN.lock", append(lock, '\n')); err != nil {
		return err
	}
	if err := repo.ScanSecrets(ctx, p.App); err != nil {
		return err
	}
	sha, err := repo.CommitAndPush(ctx, p.App, branch, fmt.Sprintf("deploy(%s): %s run %s", p.App, s.Environment, r.ID))
	if err != nil {
		return err
	}
	c := p.GitHubClient()
	if err := c.EnsureLabel(ctx, PRLabel, "5319e7", "Deployment plan raised by infra-pilot"); err != nil {
		return err
	}
	body := review
	if len(body) > 60000 {
		body = body[:60000] + "\n\n_(truncated; the full review is in the PR files)_\n"
	}
	pr, err := c.CreatePR(ctx, gh.BaseBranch, branch, fmt.Sprintf("infra-pilot: deploy %s (%s)", p.App, s.Environment), body, PRLabel)
	if err != nil {
		return err
	}
	head := pr.HeadSHA
	if head == "" {
		head = sha
	}
	r.PR = &PRRecord{Repo: gh.Repo, Number: pr.Number, URL: pr.URL, Branch: branch, HeadSHA: head, Raised: time.Now().UTC(), State: "OPEN"}
	return p.save(r)
}

// PRDecision gathers the facts from GitHub and applies the approval rules.
func (p *P) PRDecision(ctx context.Context, r *Run) (*github.PR, github.Decision, error) {
	if r.PR == nil {
		return nil, github.Decision{}, errors.New("this run has no pull request")
	}
	c := p.GitHubClient()
	pr, err := c.View(ctx, fmt.Sprint(r.PR.Number))
	if err != nil {
		return nil, github.Decision{}, err
	}
	f := github.Facts{PR: *pr, IsApprover: c.ApproverFunc(ctx, p.Cfg.Approval.GitHub.Approvers)}
	if pr.State == "OPEN" {
		if f.HeadTime, err = c.CommitTime(ctx, pr.HeadSHA); err != nil {
			return pr, github.Decision{}, err
		}
		if f.Reviews, err = c.Reviews(ctx, pr.Number); err != nil {
			return pr, github.Decision{}, err
		}
		if p.Cfg.Approval.GitHub.AllowCommentApproval {
			if f.Comments, err = c.Comments(ctx, pr.Number); err != nil {
				return pr, github.Decision{}, err
			}
		}
		if b, ferr := c.FileAt(ctx, "deployments/"+p.App+"/PLAN.lock", pr.HeadSHA); ferr == nil {
			var lock PlanLock
			f.LockOK = json.Unmarshal(b, &lock) == nil && lock.RunID == r.ID && lock.PlanFingerprint == r.Fingerprint
		}
	}
	g := p.Cfg.Approval.GitHub
	d := github.Decide(f, github.Rules{Approvers: g.Approvers, Required: g.RequiredApprovals, AllowCommentApproval: g.AllowCommentApproval, Environment: r.Environment})
	r.PR.State, r.PR.Decision, r.PR.HeadSHA = pr.State, d.Reason, pr.HeadSHA
	return pr, d, nil
}

// WaitForPR polls until the pull request is approved (then applies), closed, or the wait times out.
func (p *P) WaitForPR(ctx context.Context, s *spec.Spec, r *Run) error {
	interval, deadline := p.Cfg.Approval.PollInterval, time.Now().Add(p.Cfg.Approval.WaitTimeout)
	last := ""
	for {
		pr, d, err := p.PRDecision(ctx, r)
		if err != nil {
			return err
		}
		if pr.State != "OPEN" {
			p.saveOrWarn(r)
			return fmt.Errorf("pull request #%d was %s without an approved deployment", pr.Number, strings.ToLower(pr.State))
		}
		if d.Approved {
			return p.ApplyFromPR(ctx, s, r, d)
		}
		if d.Reason != last {
			p.say("  … %s", d.Reason)
			last = d.Reason
		}
		if time.Now().After(deadline) {
			p.saveOrWarn(r)
			return fmt.Errorf("no approval within %s; the pull request stays open (run `infra-pilot watch` to apply it once approved)", p.Cfg.Approval.WaitTimeout)
		}
		select {
		case <-ctx.Done():
			p.saveOrWarn(r)
			return ctx.Err()
		case <-time.After(interval):
		}
	}
}

// ApplyFromPR applies an approved pull request's plan, comments the result, and merges when healthy.
func (p *P) ApplyFromPR(ctx context.Context, s *spec.Spec, r *Run, d github.Decision) error {
	c := p.GitHubClient()
	n := r.PR.Number
	planBin := filepath.Join(p.RunDir(r.ID), "plan.bin")
	fp, ferr := tf.Fingerprint(planBin, filepath.Join(p.TFDir(), ".terraform.lock.hcl"))
	if ferr != nil || fp != r.Fingerprint {
		msg := "✗ **Not applied: the plan is stale.** The plan the agent holds no longer matches PLAN.lock. Re-run `infra-pilot deploy " + p.App + "` to raise a fresh pull request."
		_ = c.Close(ctx, n, msg)
		r.Outcome, r.PR.State = "stale plan", "CLOSED"
		p.saveOrWarn(r)
		return errors.New("the plan changed after it was raised; the pull request was closed")
	}
	var who, refs []string
	at := time.Time{}
	method := "review"
	for _, a := range d.Approvals {
		who = append(who, a.Login)
		refs = append(refs, a.Reference)
		if a.At.After(at) {
			at = a.At
		}
		if a.Method == "comment" {
			method = "comment"
		}
	}
	rec := &approval.Record{RunID: r.ID, App: p.App, Environment: s.Environment, Fingerprint: r.Fingerprint,
		Approver: strings.Join(who, ", "), ApprovedAt: at, Method: "github-" + method,
		Reference: fmt.Sprintf("%s#%d %s", r.PR.Repo, n, strings.Join(refs, " "))}
	if r.Review != nil {
		rec.Recommendation = r.Review.Recommendation
	}
	p.say("  ✓ approved   %s on pull request #%d", strings.Join(who, ", "), n)
	err := p.applyFn()(ctx, s, r, rec)
	_ = c.Comment(ctx, n, p.resultComment(r, err))
	if err == nil && r.Outcome == "deployed and healthy" {
		if merr := c.Merge(ctx, n); merr == nil {
			r.PR.State = "MERGED"
		} else {
			p.say("  note: could not merge pull request #%d: %v", n, merr)
		}
	}
	if serr := p.save(r); err == nil {
		err = serr
	}
	return err
}

func (p *P) resultComment(r *Run, err error) string {
	var b strings.Builder
	healthy, total := 0, 0
	var bad []string
	endpoint := ""
	for _, c := range r.Health {
		if c.Skipped {
			continue
		}
		total++
		if c.OK {
			healthy++
			if endpoint == "" && c.URL != "" {
				endpoint = c.URL
			}
		} else {
			bad = append(bad, c.Service)
		}
	}
	switch {
	case err == nil && r.Outcome == "deployed and healthy":
		fmt.Fprintf(&b, "✔ **Deployed and healthy**: %d/%d services healthy.", healthy, total)
		if endpoint != "" {
			fmt.Fprintf(&b, " Endpoint: `%s`.", endpoint)
		}
		b.WriteString(" Merging this pull request.\n")
	case r.Outcome == "deployed with unhealthy services":
		fmt.Fprintf(&b, "✗ **Deployed with unhealthy services** (%d/%d healthy): %s. The pull request stays open.\n", healthy, total, strings.Join(bad, ", "))
		if d, rerr := os.ReadFile(filepath.Join(p.RunDir(r.ID), "diagnosis.md")); rerr == nil {
			lines := strings.Split(string(d), "\n")
			if len(lines) > 40 {
				lines = append(lines[:40], "…")
			}
			b.WriteString("\n<details><summary>AI diagnosis</summary>\n\n" + strings.Join(lines, "\n") + "\n</details>\n")
		}
	default:
		msg := r.Outcome
		if err != nil {
			msg = firstLine(err.Error())
		}
		fmt.Fprintf(&b, "✗ **Not deployed**: %s. The pull request stays open.\n", msg)
	}
	fmt.Fprintf(&b, "\n_Run `%s`, plan `%s`._\n", r.ID, short(r.Fingerprint))
	return b.String()
}

// PRMarkdown is the review committed to the PR (review/README.md) and used as its description.
func (p *P) PRMarkdown(r *Run, s *spec.Spec) string {
	var b strings.Builder
	w := func(f string, a ...any) { fmt.Fprintf(&b, f+"\n", a...) }
	w("## infra-pilot deployment plan: %s", p.App)
	w("")
	w("| | |")
	w("|---|---|")
	w("| Environment | %s |", s.Environment)
	w("| Target | %s / %s |", s.Target.Cloud, s.Target.Runtime)
	w("| Run | `%s` |", r.ID)
	w("| Plan fingerprint | `%s` |", short(r.Fingerprint))
	if r.Review != nil {
		w("| AI recommendation | **%s** (%s risk) |", strings.ReplaceAll(r.Review.Recommendation, "_", " "), r.Review.RiskLevel)
	}
	if r.Plan != nil {
		w("")
		w("### Plan")
		w("%d to create · %d to update · %d to replace · %d to delete", r.Plan.Create, r.Plan.Update, r.Plan.Replace, r.Plan.Delete)
		if len(r.Plan.Risky) > 0 {
			w("")
			w("**Destructive changes**")
			for _, c := range r.Plan.Risky {
				w("- `%s` %v", c.Address, c.Actions)
			}
		}
	}
	if r.Gates != nil {
		bl, ac, ad := r.Gates.Counts()
		w("")
		w("### Checks")
		w("**%d blocking · %d accepted (risk register) · %d verified false positive · %d advisory**", bl, ac, r.Gates.VerifiedCount(), ad)
		w("")
		w("| Control | Result | Findings |")
		w("|---|---|---|")
		for _, t := range r.Gates.Tools {
			w("| %s | %s | %d |", t.Tool, t.Status, t.Findings)
		}
		accepted := map[string]string{}
		for _, f := range r.Gates.Findings {
			if f.Blocking {
				w("- ✗ **%s %s** %s: %s", f.Tool, f.ID, f.Resource, f.Title)
			} else if f.Accepted != "" {
				accepted[f.ID] = f.Accepted
			}
		}
		if len(accepted) > 0 {
			ids := make([]string, 0, len(accepted))
			for id := range accepted {
				ids = append(ids, id)
			}
			sort.Strings(ids)
			w("")
			w("<details><summary>Accepted risks (%d)</summary>", len(ids))
			w("")
			for _, id := range ids {
				w("- `%s`: %s", id, strings.Join(strings.Fields(accepted[id]), " "))
			}
			w("</details>")
		}
	}
	if r.Review != nil {
		w("")
		w("### AI review")
		w("%s", r.Review.Summary)
		for _, c := range r.Review.Concerns {
			w("- **%s** · %s: %s _%s_", c.Severity, c.Area, c.Issue, c.Recommendation)
		}
	}
	if len(r.Remediations) > 0 {
		w("")
		w("### Self-remediation")
		for _, a := range r.Remediations {
			w("- attempt %d: %s", a.N, a.Result)
		}
	}
	w("")
	w("---")
	w("**Approve this PR to deploy.** Changes after approval require re-approval. infra-pilot applies exactly the plan recorded in `PLAN.lock`, then comments the result and merges when the deployment is healthy.")
	return b.String()
}

func short(s string) string {
	if len(s) > 16 {
		return s[:16]
	}
	return s
}
