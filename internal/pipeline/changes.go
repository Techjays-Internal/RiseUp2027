package pipeline

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"

	"infra-pilot/internal/execx"
	"infra-pilot/internal/fsutil"
	"infra-pilot/internal/report"
	"infra-pilot/internal/scan"
	"infra-pilot/internal/spec"
)

// State remembers what the last successful plan was built from, so a run only redoes
// the work that a change actually requires.
type State struct {
	RepoFingerprint string    `json:"repo_fingerprint"`
	SpecHash        string    `json:"spec_hash"`
	TerraformHash   string    `json:"terraform_hash"`
	VarFile         string    `json:"var_file"` // images/function packages of the last build
	PlanRun         string    `json:"plan_run"`
	Updated         time.Time `json:"updated"`
}

// changes describes what differs from the last successful plan.
type changes struct {
	first          bool // no previous state: behave as before
	repoChanged    bool
	profileChanged bool
	repoFP         string
	prev           State
}

func (p *P) statePath() string { return filepath.Join(p.DeployDir(), ".state.json") }

func (p *P) loadState() (State, bool) {
	var s State
	b, err := os.ReadFile(p.statePath())
	if err != nil || json.Unmarshal(b, &s) != nil {
		return s, false
	}
	return s, true
}

// saveState records the state of the last successful plan. It is written atomically (a reader never
// sees truncated JSON, which loadState would treat as "no state") under the per-app lock; a write
// failure is reported, not fatal (the next run just treats the repository as changed).
func (p *P) saveState(s State) {
	s.Updated = time.Now().UTC()
	b, _ := json.MarshalIndent(s, "", "  ")
	unlock, err := p.lockApp(context.Background())
	if err != nil {
		p.warn("could not lock %s: %v", p.statePath(), err)
		return
	}
	defer unlock()
	if err := fsutil.WriteAtomic(p.statePath(), b, 0o600); err != nil {
		p.warn("could not save %s: %v", p.statePath(), err)
	}
}

// detectChanges compares the repository with the state of the last successful plan.
func (p *P) detectChanges(ctx context.Context, repo string) *changes {
	ch := &changes{}
	prev, ok := p.loadState()
	ch.prev = prev
	fp, err := repoFingerprint(ctx, repo)
	if err != nil {
		fmt.Fprintf(p.Out, "    note: cannot fingerprint the repository (%v); treating it as changed\n", err)
		fp = "unknown-" + time.Now().String()
	}
	// Dockerfiles infra-pilot generated (deployments/<app>/build) are build inputs too: a fix to one
	// must rebuild the image (a self-healing Dockerfile fix was once skipped as "repository unchanged").
	fp += "+" + hashTree(filepath.Join(p.DeployDir(), "build"))
	ch.repoFP = fp
	if !ok {
		ch.first = true
		return ch
	}
	ch.repoChanged = prev.RepoFingerprint != fp
	if ch.repoChanged {
		// Did the application's shape change (services, ports, datastores, configuration names),
		// or only its code? Compare a fresh scan with the profile the spec was drafted from.
		if prof, err := scan.Scan(repo); err == nil {
			now, _ := json.Marshal(prof)
			old, rerr := os.ReadFile(filepath.Join(p.DeployDir(), "app-profile.json"))
			if rerr == nil {
				ch.profileChanged = !sameProfile(now, old)
			}
		}
	}
	return ch
}

// repoFingerprint is the commit plus uncommitted changes for git repositories, otherwise a
// hash of every file's path, size and modification time (dependency and build folders skipped).
func repoFingerprint(ctx context.Context, repo string) (string, error) {
	h := sha256.New()
	if head, err := execx.Run(ctx, execx.Cmd{Name: "git", Args: []string{"-C", repo, "rev-parse", "HEAD"}, Timeout: 30 * time.Second}); err == nil {
		st, err := execx.Run(ctx, execx.Cmd{Name: "git", Args: []string{"-C", repo, "status", "--porcelain", "--untracked-files=normal"}, Timeout: time.Minute})
		if err != nil {
			return "", err
		}
		_, _ = io.WriteString(h, head.Stdout+st.Stdout) // hash writes never fail
		// Content of modified files, so repeated edits to the same file are detected.
		// Porcelain lines are "XY <path>": the two status columns may start with a space, so never trim them.
		for _, line := range strings.Split(strings.TrimRight(st.Stdout, "\n"), "\n") {
			if len(line) > 3 {
				path := line[3:]
				if _, after, ok := strings.Cut(path, " -> "); ok { // renames: "old -> new"
					path = after
				}
				if b, err := os.ReadFile(filepath.Join(repo, strings.Trim(path, `"`))); err == nil { // #nosec G304 -- file listed by git status in the repository; only hashed
					h.Write(b)
				}
			}
		}
		return "git:" + hex.EncodeToString(h.Sum(nil))[:16], nil
	}
	skip := map[string]bool{".git": true, "node_modules": true, "vendor": true, "dist": true, "build": true,
		".next": true, ".turbo": true, "__pycache__": true, ".venv": true, ".terraform": true, "target": true}
	var lines []string
	err := filepath.WalkDir(repo, func(path string, d fs.DirEntry, err error) error {
		if err != nil {
			return nil
		}
		if d.IsDir() {
			if path != repo && skip[d.Name()] {
				return filepath.SkipDir
			}
			return nil
		}
		info, err := d.Info()
		if err != nil {
			return nil
		}
		rel, _ := filepath.Rel(repo, path)
		lines = append(lines, fmt.Sprintf("%s|%d|%d", rel, info.Size(), info.ModTime().UnixNano()))
		return nil
	})
	if err != nil {
		return "", err
	}
	sort.Strings(lines)
	_, _ = io.WriteString(h, strings.Join(lines, "\n"))
	return "files:" + hex.EncodeToString(h.Sum(nil))[:16], nil
}

// hashFiles hashes the named files in dir (missing files count as empty).
func hashFiles(dir string, names ...string) string {
	h := sha256.New()
	for _, n := range names {
		b, _ := os.ReadFile(filepath.Join(dir, n)) // #nosec G304 -- fixed file names in the deployment directory
		_, _ = io.WriteString(h, n+"\x00")
		h.Write(b)
		h.Write([]byte{0})
	}
	return hex.EncodeToString(h.Sum(nil))[:16]
}

func (p *P) specHash() string { return hashFiles(p.DeployDir(), "deploy.yaml") }

// terraformHash covers everything a plan depends on besides the spec and the repository: the
// root files, staged config files, the library modules and the infra-pilot binary itself. A plan
// made before a module or infra-pilot fix must not be reused (it once kept a broken nginx config).
func (p *P) terraformHash() string {
	h := sha256.New()
	_, _ = io.WriteString(h, hashFiles(p.TFDir(), "main.tf", "custom.tf", "providers.tf", "cluster-addons.tf", "backend.hcl"))
	for _, dir := range []string{filepath.Join(p.TFDir(), "files"), filepath.Join(p.Cfg.Root, "modules")} {
		_ = filepath.WalkDir(dir, func(path string, d fs.DirEntry, err error) error {
			if err != nil || d.IsDir() {
				if d != nil && d.IsDir() && (d.Name() == ".terraform" || d.Name() == "tests") {
					return filepath.SkipDir
				}
				return nil
			}
			if !d.Type().IsRegular() {
				return nil // symlinks and special files are not followed
			}
			b, _ := os.ReadFile(path) // #nosec G122 G304 -- regular file under the staged files or the module library (symlinks skipped above); only hashed
			_, _ = io.WriteString(h, path+"\x00")
			h.Write(b)
			return nil
		})
	}
	if exe, err := os.Executable(); err == nil {
		if fi, err := os.Stat(exe); err == nil {
			_, _ = io.WriteString(h, fmt.Sprintf("bin\x00%d\x00%d", fi.Size(), fi.ModTime().UnixNano()))
		}
	}
	return hex.EncodeToString(h.Sum(nil))[:16]
}

func sameJSON(a, b []byte) bool {
	var x, y any
	if json.Unmarshal(a, &x) != nil || json.Unmarshal(b, &y) != nil {
		return false
	}
	ax, _ := json.Marshal(x)
	by, _ := json.Marshal(y)
	return bytes.Equal(ax, by)
}

// sameProfile compares two scanned application profiles, ignoring schema_version: a scanner
// upgrade that bumps the version but finds the same services, ports, datastores and settings is
// not a structure change. (On 12 Dec a committed v1 profile against the v2 scanner made a routine
// redeploy redraft the reviewed spec and regenerate the Terraform; the gates blocked the result.)
func sameProfile(a, b []byte) bool {
	var x, y map[string]any
	if json.Unmarshal(a, &x) != nil || json.Unmarshal(b, &y) != nil {
		return sameJSON(a, b)
	}
	delete(x, "schema_version")
	delete(y, "schema_version")
	ax, _ := json.Marshal(x)
	by, _ := json.Marshal(y)
	return bytes.Equal(ax, by)
}

// backupSpec keeps the current deploy.yaml before the AI redrafts it, so human edits are never lost.
func (p *P) backupSpec() string {
	b, err := os.ReadFile(p.SpecPath())
	if err != nil {
		return ""
	}
	dst := filepath.Join(p.DeployDir(), "deploy."+time.Now().UTC().Format("20060102T150405Z")+".yaml.bak")
	if os.WriteFile(dst, b, 0o600) != nil { // #nosec G703 -- deployments/<app>/deploy.<UTC timestamp>.yaml.bak
		return ""
	}
	return dst
}

// copyFile copies src to dst with the given permissions (callers copy files infra-pilot wrote:
// run artefacts 0600, deployment files keep their source mode).
func copyFile(src, dst string, perm fs.FileMode) error {
	b, err := os.ReadFile(src) // #nosec G304 -- file of a run or deployment directory written by infra-pilot
	if err != nil {
		return err
	}
	return os.WriteFile(dst, b, perm) // #nosec G703 -- destination in a run or deployment directory built by infra-pilot
}

// permOf is the permission bits of path (0600 when it cannot be read).
func permOf(path string) fs.FileMode {
	if st, err := os.Stat(path); err == nil {
		return st.Mode().Perm()
	}
	return 0o600
}

// hashTree hashes every file below dir (empty string when dir does not exist).
func hashTree(dir string) string {
	h := sha256.New()
	_ = filepath.WalkDir(dir, func(path string, d fs.DirEntry, err error) error {
		if err != nil || !d.Type().IsRegular() {
			return nil // directories, symlinks and special files are not followed
		}
		b, _ := os.ReadFile(path) // #nosec G122 G304 -- regular file under dir (symlinks skipped above); only hashed
		_, _ = io.WriteString(h, path+"\x00")
		h.Write(b)
		return nil
	})
	return hex.EncodeToString(h.Sum(nil))[:12]
}

// Outcomes of a run whose plan changes nothing: no approval is asked and nothing is applied.
const (
	OutcomeUpToDate         = "up to date"
	OutcomeNothingToDestroy = "nothing to destroy"
)

// NoChanges reports whether the run's plan creates, updates, replaces and deletes nothing.
func NoChanges(r *Run) bool {
	if r == nil || r.Plan == nil {
		return false
	}
	return r.Plan.Create+r.Plan.Update+r.Plan.Replace+r.Plan.Delete == 0
}

// nothingToDo finishes a run whose plan is empty: there is nothing to approve or apply. A deploy
// reports "already up to date" with the current public URLs (read from `terraform output`, no
// health checks: nothing changed); a destroy reports "nothing to destroy". Both succeed.
func (p *P) nothingToDo(ctx context.Context, s *spec.Spec, r *Run) error {
	r.begin("apply")
	if r.Kind == "destroy" {
		r.end("apply", "skipped", "nothing to destroy: the destroy plan deletes nothing")
		r.Outcome = OutcomeNothingToDestroy
		p.say("\n  Nothing to destroy: %s has no deployed resources (no approval needed).", p.App)
		p.refreshReport(r, s)
		return nil
	}
	r.end("apply", "skipped", "no changes: infrastructure already matches")
	p.say("\n  Already up to date — nothing to deploy (the plan has no changes, so no approval is needed).")
	p.step("no changes: reading the current endpoints from terraform output")

	r.begin("verify")
	live := p.LiveURLs
	if live == nil {
		live = p.Open
	}
	urls, err := live(ctx, s)
	switch {
	case err != nil:
		r.end("verify", "skipped", "current endpoints unavailable: "+firstLine(err.Error()))
		fmt.Fprintf(p.Out, "    endpoints: %v\n", err)
	default:
		r.Live = urls
		r.end("verify", "skipped", fmt.Sprintf("no changes; live: %s", strings.Join(urls, ", ")))
	}
	r.Outcome = OutcomeUpToDate
	p.refreshReport(r, s)
	return nil
}

// refreshReport rewrites review.html with the final outcome (best effort).
func (p *P) refreshReport(r *Run, s *spec.Spec) {
	if _, err := report.Write(p.RunDir(r.ID), p.ReportInput(r, s)); err != nil {
		fmt.Fprintf(p.Out, "    note: report not refreshed: %v\n", err)
	}
}
