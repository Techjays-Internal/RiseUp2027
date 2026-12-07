package github

import (
	"context"
	"encoding/json"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"strings"
)

// Repo: the agent's clone of the deployments repository: the agent's clone of the deployments repository: one branch
// per run containing the reviewed deployment (spec, Terraform, build files, review and
// PLAN.lock). Only an allow-list of files is copied, and everything is secret-scanned
// before it is committed.

// Repo is a local clone of the deployments repository.
type Repo struct {
	Dir      string // clone location
	CloneURL string // e.g. https://github.com/<owner>/<name>.git (a local path in tests)
	Base     string // base branch
	Run      Runner
}

func (r *Repo) git(ctx context.Context, args ...string) (string, error) {
	return r.Run(ctx, r.Dir, "", "git", args...)
}

// Ensure clones the repository if needed and fetches the latest state.
func (r *Repo) Ensure(ctx context.Context) error {
	if _, err := os.Stat(filepath.Join(r.Dir, ".git")); err != nil {
		if err := os.MkdirAll(filepath.Dir(r.Dir), 0o755); err != nil { // #nosec G301 -- parent of the deployments clone
			return err
		}
		if _, err := r.Run(ctx, filepath.Dir(r.Dir), "", "git", "clone", "--quiet", r.CloneURL, filepath.Base(r.Dir)); err != nil {
			return fmt.Errorf("clone deployments repository: %w", err)
		}
	}
	if _, err := r.git(ctx, "fetch", "--quiet", "--prune", "origin"); err != nil {
		return fmt.Errorf("fetch deployments repository: %w", err)
	}
	return r.identity(ctx)
}

// identity sets a commit identity in the clone only when none is configured.
func (r *Repo) identity(ctx context.Context) error {
	if out, _ := r.git(ctx, "config", "user.email"); strings.TrimSpace(out) != "" {
		return nil
	}
	if _, err := r.git(ctx, "config", "user.name", "infra-pilot"); err != nil {
		return err
	}
	_, err := r.git(ctx, "config", "user.email", "infra-pilot@users.noreply.github.com")
	return err
}

// StartBranch checks out a fresh branch from the latest base. An empty repository gets
// an initial base commit first.
func (r *Repo) StartBranch(ctx context.Context, branch string) error {
	if _, err := r.git(ctx, "rev-parse", "--verify", "--quiet", "origin/"+r.Base); err != nil {
		if err := r.initBase(ctx); err != nil {
			return err
		}
	} else if _, err := r.git(ctx, "checkout", "--quiet", "-B", r.Base, "origin/"+r.Base); err != nil {
		return err
	}
	if _, err := r.git(ctx, "clean", "-fdq"); err != nil {
		return err
	}
	_, err := r.git(ctx, "checkout", "--quiet", "-B", branch)
	return err
}

func (r *Repo) initBase(ctx context.Context) error {
	if _, err := r.git(ctx, "checkout", "--quiet", "--orphan", r.Base); err != nil {
		return err
	}
	readme := "# Deployments\n\nManaged by infra-pilot. Each pull request is one reviewed deployment plan: approve it to deploy.\n"
	if err := os.WriteFile(filepath.Join(r.Dir, "README.md"), []byte(readme), 0o644); err != nil { // #nosec G306 -- repository source file (Terraform/YAML/docs) meant to be reviewed and committed; holds no secret values (gitleaks gate)
		return err
	}
	for _, args := range [][]string{{"add", "README.md"}, {"commit", "--quiet", "-m", "chore: initialise deployments repository"}, {"push", "--quiet", "-u", "origin", r.Base}} {
		if _, err := r.git(ctx, args...); err != nil {
			return fmt.Errorf("initialise base branch: %w", err)
		}
	}
	return nil
}

// allowed reports whether a deployment file may be published.
func allowed(rel string) bool {
	rel = filepath.ToSlash(rel)
	base := filepath.Base(rel)
	if strings.Contains("/"+rel+"/", "/.terraform/") || strings.HasPrefix(base, ".") ||
		strings.HasSuffix(base, ".bak") || strings.Contains(base, ".tfstate") || base == "deploy.ai.yaml" {
		return false
	}
	switch {
	case rel == "deploy.yaml":
		return true
	case strings.HasPrefix(rel, "terraform/") && !strings.Contains(strings.TrimPrefix(rel, "terraform/"), "/"):
		return strings.HasSuffix(base, ".tf") || base == "backend.hcl"
	case strings.HasPrefix(rel, "build/"):
		return true
	}
	return false
}

// Sync replaces deployments/<app>/ in the clone with the allowed files from src.
func (r *Repo) Sync(src, app string) ([]string, error) {
	dst := filepath.Join(r.Dir, "deployments", app)
	if !strings.HasPrefix(dst, filepath.Clean(r.Dir)+string(filepath.Separator)) {
		return nil, fmt.Errorf("refusing to write outside the clone: %s", dst)
	}
	if err := os.RemoveAll(dst); err != nil {
		return nil, err
	}
	var copied []string
	err := filepath.WalkDir(src, func(path string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		rel, _ := filepath.Rel(src, path)
		if d.IsDir() {
			if d.Name() == ".terraform" {
				return filepath.SkipDir
			}
			return nil
		}
		// Regular files only: a symlink in the deployment directory must not copy a file from
		// elsewhere on the machine (for example credentials) into the pull request.
		if !d.Type().IsRegular() || !allowed(rel) {
			return nil
		}
		b, err := os.ReadFile(path) // #nosec G122 G304 -- regular file under src found by WalkDir (symlinks skipped above)
		if err != nil {
			return err
		}
		out := filepath.Join(dst, rel)
		if err := os.MkdirAll(filepath.Dir(out), 0o755); err != nil { // #nosec G301 -- repository source file (Terraform/YAML/docs) meant to be reviewed and committed; holds no secret values (gitleaks gate)
			return err
		}
		copied = append(copied, filepath.ToSlash(rel))
		return os.WriteFile(out, b, 0o644) // #nosec G306 G703 -- repository source file (Terraform/YAML/docs) meant to be reviewed and committed; holds no secret values (gitleaks gate); out is the clone + a path relative to src from WalkDir
	})
	return copied, err
}

// Write writes a file inside deployments/<app>/ of the clone.
func (r *Repo) Write(app, rel string, data []byte) error {
	p := filepath.Join(r.Dir, "deployments", app, rel)
	if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil { // #nosec G301 -- repository source file (Terraform/YAML/docs) meant to be reviewed and committed; holds no secret values (gitleaks gate)
		return err
	}
	return os.WriteFile(p, data, 0o644) // #nosec G306 -- repository source file (Terraform/YAML/docs) meant to be reviewed and committed; holds no secret values (gitleaks gate)
}

// ScanSecrets runs gitleaks over deployments/<app>/ and fails on any finding.
func (r *Repo) ScanSecrets(ctx context.Context, app string) error {
	report := filepath.Join(r.Dir, ".git", "gitleaks-report.json")
	defer os.Remove(report)
	if _, err := r.Run(ctx, r.Dir, "", "gitleaks", "dir", filepath.Join("deployments", app), "--no-banner", "--exit-code", "0", "-f", "json", "-r", report); err != nil {
		return fmt.Errorf("secret scan: %w", err)
	}
	b, _ := os.ReadFile(report) // #nosec G304 -- gitleaks report written by infra-pilot into .git/
	var leaks []struct {
		RuleID    string `json:"RuleID"`
		File      string `json:"File"`
		StartLine int    `json:"StartLine"`
	}
	if len(strings.TrimSpace(string(b))) > 0 {
		if err := json.Unmarshal(b, &leaks); err != nil {
			return fmt.Errorf("secret scan output: %w", err)
		}
	}
	if len(leaks) > 0 {
		var where []string
		for _, l := range leaks {
			rel, _ := filepath.Rel(r.Dir, l.File)
			where = append(where, fmt.Sprintf("%s:%d (%s)", rel, l.StartLine, l.RuleID))
		}
		return fmt.Errorf("possible secrets found, nothing was pushed: %s", strings.Join(where, ", "))
	}
	return nil
}

// CommitAndPush commits deployments/<app>/ and pushes the branch; it returns the commit SHA.
func (r *Repo) CommitAndPush(ctx context.Context, app, branch, message string) (string, error) {
	if _, err := r.git(ctx, "add", "-A", filepath.Join("deployments", app)); err != nil {
		return "", err
	}
	if _, err := r.git(ctx, "commit", "--quiet", "-m", message); err != nil {
		return "", fmt.Errorf("commit: %w", err)
	}
	sha, err := r.git(ctx, "rev-parse", "HEAD")
	if err != nil {
		return "", err
	}
	if _, err := r.git(ctx, "push", "--quiet", "-u", "origin", branch); err != nil {
		return "", fmt.Errorf("push: %w", err)
	}
	return strings.TrimSpace(sha), nil
}
