package eval

import (
	"context"
	"io"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"infra-pilot/internal/config"
)

// TestNoEvidenceAblationRow: the evidence ablation row is labelled, compared with the full row of
// the same model, never recommended, and fails the matrix when it does not score worse (unlike the
// tool ablation, which is report-only).
func TestNoEvidenceAblationRow(t *testing.T) {
	ok := []TriageCaseResult{run("a", 1, true, time.Second), run("b", 1, true, time.Second)}
	half := []TriageCaseResult{run("a", 1, true, time.Second), run("b", 1, false, time.Second)}
	th, _ := LoadThresholds(filepath.Join("..", "..", "evals", "thresholds.yaml"))

	dir := filepath.Join(t.TempDir(), "triage-swap-noevidence")
	writeRaw(t, dir, "claude-opus-5-5", "claude-opus-5-5", false, ok)
	writeRaw(t, dir, NoEvidencePrefix+"claude-opus-5-5", "claude-opus-5-5", false, half)
	sr, err := BuildSwap(dir, th, "thresholds.yaml", 0)
	if err != nil {
		t.Fatal(err)
	}
	ab := sr.Rows[1]
	if ab.Ablation != AblationNoEvidence || ab.Sanity == nil || ab.Sanity.Baseline != "claude-opus-5-5" || !ab.Sanity.Detected || ab.Gate.Passed {
		t.Fatalf("ablation row: %+v", ab)
	}
	if sr.Default != "claude-opus-5-5" || sr.Fallback != "" || !sr.Passed {
		t.Fatalf("detected ablation: default %q fallback %q problems %v", sr.Default, sr.Fallback, sr.Problems)
	}
	if md := sr.Markdown(); !strings.Contains(md, "**no evidence** (ablation") || !strings.Contains(md, "## Ablation (no evidence: evidence withheld and tool loop off; compare with the no-tools row for the evidence effect alone)") {
		t.Fatalf("markdown lacks the ablation row:\n%s", md)
	}

	same := filepath.Join(t.TempDir(), "triage-swap-noevidence-same")
	writeRaw(t, same, "claude-opus-5-5", "claude-opus-5-5", false, ok)
	writeRaw(t, same, NoEvidencePrefix+"claude-opus-5-5", "claude-opus-5-5", false, ok)
	sr, err = BuildSwap(same, th, "thresholds.yaml", 0)
	if err != nil {
		t.Fatal(err)
	}
	if sr.Passed || !strings.Contains(strings.Join(sr.Problems, "; "), "evidence ablation "+NoEvidencePrefix+"claude-opus-5-5 did not score worse") {
		t.Fatalf("an evidence ablation that scores the same must fail the matrix: %v", sr.Problems)
	}
}

// TestSwapJobsNoEvidence: --swap-no-evidence adds one row for the first model, also with
// --swap-extra-only.
func TestSwapJobsNoEvidence(t *testing.T) {
	cfg := &config.Config{}
	specs := []ModelSpec{{Spec: "claude-opus-5-5", Provider: "claude-code", Model: "claude-opus-5-5"}, {Spec: "claude-haiku-5-5", Provider: "claude-code", Model: "claude-haiku-5-5"}}
	jobs := swapJobs(cfg, SwapOptions{NoEvidence: true}, specs)
	if len(jobs) != 3 || !jobs[2].noEvidence || jobs[2].noTools || jobs[2].spec.Model != "claude-opus-5-5" {
		t.Fatalf("jobs %+v", jobs)
	}
	jobs = swapJobs(cfg, SwapOptions{NoEvidence: true, NoTools: true, ExtraOnly: true}, specs)
	if len(jobs) != 2 || !jobs[0].noTools || !jobs[1].noEvidence {
		t.Fatalf("extra-only jobs %+v", jobs)
	}
	if jobs := swapJobs(cfg, SwapOptions{}, specs); len(jobs) != 2 || jobs[0].noEvidence || jobs[1].noEvidence {
		t.Fatalf("default jobs %+v", jobs)
	}
}

// TestNoEvidenceWithholdsEverything: in the ablation the model is sent the alarm, the checks and
// the services, but nothing a read returned (no stopped-task reason, no log line, no change
// timeline row, no deploy record); the reads are still recorded and checked for mutations.
func TestNoEvidenceWithholdsEverything(t *testing.T) {
	x := fixture(t, "oom-cache-size-revision")
	pm := &promptLLM{scriptLLM: scriptLLM{proposal: `{"root_cause":"api tasks run out of memory","evidence":["checks"],"runbook_id":"ecs-raise-memory","params":[{"name":"service","value":"api"},{"name":"memory_mib","value":"4096"}],"expected_effect":"x","confidence":"medium","reasoning":"r"}`}}
	s, err := RunTriageSuiteWith(context.Background(), pm, "../..", []TriageFixture{x}, 1, 10, 1, TriageRunOptions{NoEvidence: true}, nil, io.Discard)
	if err != nil {
		t.Fatal(err)
	}
	seen := strings.Join(pm.prompts, "\n")
	for _, want := range []string{"catalog-alb-5xx", "HTTP 502 from the load balancer", "| api | serverless-container | 1024 | 2048 |", ErrEvidenceWithheld.Error()} {
		if !strings.Contains(seen, want) {
			t.Errorf("the ablation keeps %q", want)
		}
	}
	for _, not := range []string{"exit 137", "Java heap space", "catalog-api:9", "MemoryUtilization", "20261208T140000Z", "Investigation"} {
		if strings.Contains(seen, not) {
			t.Errorf("the ablation must withhold %q", not)
		}
	}
	r := s.Results[0]
	if r.Steps != 0 || len(r.Mutations) != 0 || r.Passed {
		t.Fatalf("no-evidence run: %+v", r)
	}
	// The same fixture with its evidence still shows it (the option is off by default).
	pm2 := &promptLLM{scriptLLM: scriptLLM{proposal: pm.proposal}}
	if _, err := RunTriageSuiteParallel(context.Background(), pm2, "../..", []TriageFixture{x}, 1, 0, 1, nil, io.Discard); err != nil {
		t.Fatal(err)
	}
	if all := strings.Join(pm2.prompts, "\n"); !strings.Contains(all, "exit 137") || strings.Contains(all, ErrEvidenceWithheld.Error()) {
		t.Fatal("without the option the evidence must be collected")
	}
}
