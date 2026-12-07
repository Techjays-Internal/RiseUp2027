package pipeline

// Scalability of the agent itself: bounded retries of transient model-call failures, AWS CLI
// throttling retries, configurable Terraform parallelism and run-history retention. See
// docs/scalability/SCALABILITY-REPORT.md.

import (
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"

	"infra-pilot/internal/config"
	"infra-pilot/internal/llm"
)

// ---------------------------------------------------------------- AWS CLI

// awsEnv is ExecEnv plus the AWS CLI retry settings (adaptive retry mode, 8 attempts) for
// throttled or transiently failing API calls. Used for `aws` commands only.
func (p *P) awsEnv() []string { return config.AWSCLIRetryEnv(p.ExecEnv()) }

// ---------------------------------------------------------------- Terraform parallelism

// parallelism returns Terraform's -parallelism from iac.parallelism (default 30), capped at
// limit when limit > 0 (destroys use at most 10).
func (p *P) parallelism(limit int) int {
	n := p.Cfg.TerraformParallelism()
	if limit > 0 && n > limit {
		return limit
	}
	return n
}

// ---------------------------------------------------------------- model-call retries

// Bounded retries of transient model-call failures live in internal/llm (retry.go): llm.New wraps
// every provider. The pipeline only sends the retry lines to its own output.
func retryLog(pr llm.Provider, w io.Writer) llm.Provider { return llm.WithRetryLog(pr, w) }

// ---------------------------------------------------------------- run-history retention

var runIDRx = regexp.MustCompile(`^\d{8}T\d{6}Z`)

// pruneRuns deletes the oldest finished runs of this deployment beyond runs.keep (0 = keep all).
// It never deletes: the newest `keep` runs, the latest run, runs without a readable run.json (in
// progress), runs awaiting approval, runs with an open pull request, and the run whose plan and
// images the change detection reuses (.state.json). It returns the deleted run IDs.
func (p *P) pruneRuns() []string {
	keep := p.Cfg.Runs.Keep
	if keep <= 0 {
		return nil
	}
	entries, err := os.ReadDir(p.RunsDir())
	if err != nil {
		return nil
	}
	var ids []string
	for _, e := range entries {
		if e.IsDir() && runIDRx.MatchString(e.Name()) {
			ids = append(ids, e.Name())
		}
	}
	if len(ids) <= keep {
		return nil
	}
	sort.Sort(sort.Reverse(sort.StringSlice(ids))) // newest first (IDs are UTC timestamps)
	protected := map[string]bool{}
	if b, err := os.ReadFile(filepath.Join(p.RunsDir(), "latest")); err == nil {
		protected[strings.TrimSpace(string(b))] = true
	}
	if st, ok := p.loadState(); ok {
		protected[st.PlanRun] = true
		if st.VarFile != "" {
			protected[filepath.Base(filepath.Dir(st.VarFile))] = true
		}
	}
	var deleted []string
	for _, id := range ids[keep:] {
		if protected[id] {
			continue
		}
		r, err := p.LoadRun(id)
		if err != nil || r.Outcome == "" || Approvable(r) {
			continue
		}
		if r.PR != nil && r.PR.State != "MERGED" && r.PR.State != "CLOSED" {
			continue
		}
		if err := os.RemoveAll(p.RunDir(id)); err == nil {
			deleted = append(deleted, id)
		}
	}
	if len(deleted) > 0 {
		fmt.Fprintf(p.Out, "    run history: removed %d old run(s) of %s (runs.keep = %d)\n", len(deleted), p.App, keep)
	}
	return deleted
}
