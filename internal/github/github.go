// Package github talks to GitHub through the `gh` CLI (pull requests, reviews, comments,
// team membership), decides pull-request approvals, and manages the agent's clone of the
// deployments repository (Repo). All calls go through an injectable Runner so they can be
// tested without network access.
package github

import (
	"bufio"
	"context"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"strings"
	"time"

	"infra-pilot/internal/execx"
)

// Runner executes a command and returns its standard output.
type Runner func(ctx context.Context, dir string, stdin string, name string, args ...string) (string, error)

// ExecRunner runs real commands with a hard timeout; env is added to the environment (e.g. GH_TOKEN).
func ExecRunner(env []string) Runner {
	return func(ctx context.Context, dir, stdin, name string, args ...string) (string, error) {
		cmd := execx.Cmd{Name: name, Args: args, Dir: dir, Env: env, Timeout: 2 * time.Minute}
		if stdin != "" {
			cmd.Stdin = strings.NewReader(stdin)
		}
		res, err := execx.Run(ctx, cmd)
		return res.Stdout, err
	}
}

// Client is a GitHub client for one repository ("<owner>/<name>").
type Client struct {
	Repo string
	Run  Runner
}

// PR is the subset of pull-request data infra-pilot needs.
type PR struct {
	Number     int    `json:"number"`
	URL        string `json:"url"`
	State      string `json:"state"` // OPEN | CLOSED | MERGED
	HeadSHA    string `json:"headRefOid"`
	HeadBranch string `json:"headRefName"`
	Author     struct {
		Login string `json:"login"`
	} `json:"author"`
}

// Review is a pull-request review.
type Review struct {
	ID       int64  `json:"id"`
	State    string `json:"state"` // APPROVED | CHANGES_REQUESTED | COMMENTED | DISMISSED
	CommitID string `json:"commit_id"`
	User     struct {
		Login string `json:"login"`
	} `json:"user"`
	SubmittedAt time.Time `json:"submitted_at"`
}

// Comment is an issue comment on a pull request.
type Comment struct {
	ID   int64  `json:"id"`
	Body string `json:"body"`
	User struct {
		Login string `json:"login"`
	} `json:"user"`
	CreatedAt time.Time `json:"created_at"`
}

const prFields = "number,url,state,headRefOid,headRefName,author"

// EnsureLabel creates the label if it does not exist (idempotent).
func (c *Client) EnsureLabel(ctx context.Context, name, color, desc string) error {
	_, err := c.Run(ctx, "", "", "gh", "label", "create", name, "--repo", c.Repo, "--color", color, "--description", desc, "--force")
	return err
}

// CreatePR opens a pull request and returns it.
func (c *Client) CreatePR(ctx context.Context, base, head, title, body string, labels ...string) (*PR, error) {
	args := []string{"pr", "create", "--repo", c.Repo, "--base", base, "--head", head, "--title", title, "--body-file", "-"}
	for _, l := range labels {
		args = append(args, "--label", l)
	}
	out, err := c.Run(ctx, "", body, "gh", args...)
	if err != nil {
		return nil, fmt.Errorf("create pull request: %w", err)
	}
	url := lastLine(out)
	return c.View(ctx, url)
}

// View returns a pull request by number or URL.
func (c *Client) View(ctx context.Context, ref string) (*PR, error) {
	out, err := c.Run(ctx, "", "", "gh", "pr", "view", ref, "--repo", c.Repo, "--json", prFields)
	if err != nil {
		return nil, err
	}
	pr := &PR{}
	if err := json.Unmarshal([]byte(out), pr); err != nil {
		return nil, fmt.Errorf("parse pull request: %w", err)
	}
	return pr, nil
}

// ListOpen lists open pull requests carrying a label.
func (c *Client) ListOpen(ctx context.Context, label string) ([]PR, error) {
	out, err := c.Run(ctx, "", "", "gh", "pr", "list", "--repo", c.Repo, "--label", label, "--state", "open", "--json", prFields)
	if err != nil {
		return nil, err
	}
	var prs []PR
	if strings.TrimSpace(out) == "" {
		return nil, nil
	}
	return prs, json.Unmarshal([]byte(out), &prs)
}

// Reviews returns all reviews of a pull request, oldest first.
func (c *Client) Reviews(ctx context.Context, n int) ([]Review, error) {
	out, err := c.Run(ctx, "", "", "gh", "api", "--paginate", fmt.Sprintf("repos/%s/pulls/%d/reviews", c.Repo, n), "--jq", ".[]")
	if err != nil {
		return nil, err
	}
	var rs []Review
	return rs, eachJSON(out, func(b []byte) error {
		var r Review
		if err := json.Unmarshal(b, &r); err != nil {
			return err
		}
		rs = append(rs, r)
		return nil
	})
}

// Comments returns all issue comments of a pull request, oldest first.
func (c *Client) Comments(ctx context.Context, n int) ([]Comment, error) {
	out, err := c.Run(ctx, "", "", "gh", "api", "--paginate", fmt.Sprintf("repos/%s/issues/%d/comments", c.Repo, n), "--jq", ".[]")
	if err != nil {
		return nil, err
	}
	var cs []Comment
	return cs, eachJSON(out, func(b []byte) error {
		var cm Comment
		if err := json.Unmarshal(b, &cm); err != nil {
			return err
		}
		cs = append(cs, cm)
		return nil
	})
}

// CommitTime returns the committer date of a commit.
func (c *Client) CommitTime(ctx context.Context, sha string) (time.Time, error) {
	out, err := c.Run(ctx, "", "", "gh", "api", fmt.Sprintf("repos/%s/commits/%s", c.Repo, sha), "--jq", ".commit.committer.date")
	if err != nil {
		return time.Time{}, err
	}
	return time.Parse(time.RFC3339, strings.TrimSpace(out))
}

// FileAt returns the content of a file at a ref.
func (c *Client) FileAt(ctx context.Context, path, ref string) ([]byte, error) {
	out, err := c.Run(ctx, "", "", "gh", "api", fmt.Sprintf("repos/%s/contents/%s?ref=%s", c.Repo, path, ref), "--jq", ".content")
	if err != nil {
		return nil, err
	}
	return base64.StdEncoding.DecodeString(strings.ReplaceAll(strings.TrimSpace(out), "\\n", ""))
}

// TeamMember reports whether login is an active member of org/team.
func (c *Client) TeamMember(ctx context.Context, org, team, login string) bool {
	out, err := c.Run(ctx, "", "", "gh", "api", fmt.Sprintf("orgs/%s/teams/%s/memberships/%s", org, team, login), "--jq", ".state")
	return err == nil && strings.TrimSpace(out) == "active"
}

// Comment posts a comment on a pull request.
func (c *Client) Comment(ctx context.Context, n int, body string) error {
	_, err := c.Run(ctx, "", body, "gh", "pr", "comment", fmt.Sprint(n), "--repo", c.Repo, "--body-file", "-")
	return err
}

// Merge squash-merges a pull request and deletes its branch.
func (c *Client) Merge(ctx context.Context, n int) error {
	_, err := c.Run(ctx, "", "", "gh", "pr", "merge", fmt.Sprint(n), "--repo", c.Repo, "--squash", "--delete-branch")
	return err
}

// Close closes a pull request with a comment.
func (c *Client) Close(ctx context.Context, n int, comment string) error {
	_, err := c.Run(ctx, "", "", "gh", "pr", "close", fmt.Sprint(n), "--repo", c.Repo, "--comment", comment)
	return err
}

func eachJSON(out string, f func([]byte) error) error {
	sc := bufio.NewScanner(strings.NewReader(out))
	sc.Buffer(make([]byte, 0, 64*1024), 8<<20)
	for sc.Scan() {
		line := strings.TrimSpace(sc.Text())
		if line == "" {
			continue
		}
		if err := f([]byte(line)); err != nil {
			return err
		}
	}
	return sc.Err()
}

func lastLine(s string) string {
	lines := strings.Split(strings.TrimSpace(s), "\n")
	return strings.TrimSpace(lines[len(lines)-1])
}
