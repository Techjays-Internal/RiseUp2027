package eval

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"slices"
	"sort"
	"strings"
	"sync"
	"time"

	"infra-pilot/internal/config"
	"infra-pilot/internal/llm"
)

// SwapOptions are the model-swap matrix settings (`infra-pilot eval --models ...`).
type SwapOptions struct {
	Models      []string // models under test, [provider:]model[@base_url][#API_KEY_ENV]
	Judges      []string // rubric judges: the first that differs from the model under test judges it
	NoJudge     bool
	JudgeMin    float64
	Workers     int
	Weaken      bool   // also run a weakened agent row
	WeakModel   string // the weakened agent's model
	ExtraOnly   bool   // run only the ablation / weakened rows (the full rows already exist)
	NoTools     bool   // also run the first model with the tool loop off (same effort): ablation row
	NoEvidence  bool   // also run the first model with every read withheld (same effort): ablation row
	Dir         string // matrix directory (raw results); the matrix is written next to it
	Calibration string // judge calibration set (relative to cfg.Root unless absolute)
	Only        []string
	K, Steps    int    // runs per fixture; investigation step limit
	Thresholds  string // release-gate file
	Version     string
}

// prefixWriter prefixes every line written through it (several models print at once).
type prefixWriter struct {
	mu     *sync.Mutex
	w      io.Writer
	prefix string
}

func (p *prefixWriter) Write(b []byte) (int, error) {
	p.mu.Lock()
	defer p.mu.Unlock()
	for _, l := range strings.SplitAfter(string(b), "\n") {
		if l != "" {
			fmt.Fprint(p.w, p.prefix+l)
		}
	}
	return len(b), nil
}

// providerFor builds the provider for one model spec on top of the configured LLM settings.
func providerFor(base config.LLM, m ModelSpec) (llm.Provider, config.LLM, error) {
	c := base
	c.Provider, c.Model = m.Provider, m.Model
	if m.Provider == "openai-compatible" {
		c.BaseURL, c.APIKeyEnv = m.BaseURL, m.KeyEnv
	} else if m.KeyEnv != "" {
		c.APIKeyEnv = m.KeyEnv
	}
	p, err := llm.New(c)
	return p, c, err
}

// swapJob is one row of the matrix.
type swapJob struct {
	spec       ModelSpec
	weakened   bool
	noTools    bool
	noEvidence bool
}

// RunSwap runs the triage suite (all, filtered by so.Only) on every model (in parallel,
// so.Workers fixture runs per model), judges every root cause, calibrates the judge, writes one
// raw result per model into so.Dir and the matrix itself next to it.
func RunSwap(ctx context.Context, cfg *config.Config, all []TriageFixture, so SwapOptions, w io.Writer) error {
	fx := all
	if len(so.Only) > 0 {
		fx = nil
		for _, x := range all {
			if slices.Contains(so.Only, x.Name) {
				fx = append(fx, x)
			}
		}
		if len(fx) == 0 {
			return fmt.Errorf("no triage fixture named %s", strings.Join(so.Only, ", "))
		}
	}
	specs, err := parseModelSpecs(so.Models, cfg)
	if err != nil {
		return err
	}
	var judges []ModelSpec
	if !so.NoJudge {
		if judges, err = parseModelSpecs(so.Judges, cfg); err != nil {
			return err
		}
	}
	dir := so.Dir
	if err := os.MkdirAll(dir, 0o755); err != nil { // #nosec G301 -- committed eval results
		return err
	}
	jobs := swapJobs(cfg, so, specs)
	pickJudge := func(model string) *ModelSpec {
		for i := range judges {
			if judges[i].Model != model {
				return &judges[i]
			}
		}
		if len(judges) > 0 {
			return &judges[0] // only one judge configured: same model (recorded)
		}
		return nil
	}
	judgeProv := map[string]llm.Provider{}
	for _, j := range judges {
		p, _, err := providerFor(cfg.LLM, j)
		if err != nil {
			return err
		}
		judgeProv[j.Spec] = llm.WithRetryLog(p, w)
	}

	var mu sync.Mutex
	var wg sync.WaitGroup
	errs := make([]error, len(jobs))
	for i, jb := range jobs {
		wg.Add(1)
		go func() {
			defer wg.Done()
			var judge func(context.Context, TriageFixture, *TriageCaseResult)
			if j := pickJudge(jb.spec.Model); j != nil {
				jp, jm := judgeProv[j.Spec], j.Model
				judge = func(ctx context.Context, x TriageFixture, r *TriageCaseResult) {
					if r.RootCause == "" && r.Error != "" {
						return // nothing to judge
					}
					r.Judge = JudgeRootCause(ctx, jp, jm, x.Reference(), x.Recording(), r.RootCause, r.Evidence)
				}
			}
			errs[i] = runSwapJob(ctx, cfg, so, fx, jb, judge, &mu, w)
		}()
	}
	// Judge calibration, while the models run: every judge in use scores the calibration set.
	if len(judges) > 0 && so.Calibration != "" {
		used := map[string]bool{}
		for _, jb := range jobs {
			if j := pickJudge(jb.spec.Model); j != nil {
				used[j.Spec] = true
			}
		}
		if err := calibrateJudges(ctx, cfg, so.Calibration, all, judges, used, judgeProv, dir); err != nil {
			return err
		}
	}
	wg.Wait()
	if err := errors.Join(errs...); err != nil {
		return err
	}
	return RebuildSwap(dir, so.Thresholds, so.JudgeMin, false, all, w)
}

func parseModelSpecs(ss []string, cfg *config.Config) ([]ModelSpec, error) {
	var out []ModelSpec
	for _, s := range ss {
		m, err := ParseModelSpec(s, cfg.LLM.Provider, cfg.LLM.BaseURL)
		if err != nil {
			return nil, err
		}
		out = append(out, m)
	}
	return out, nil
}

// swapJobs lists the matrix rows: every model (unless ExtraOnly), the no-tools and no-evidence
// ablations of the first model and the weakened agent.
func swapJobs(cfg *config.Config, so SwapOptions, specs []ModelSpec) []swapJob {
	var jobs []swapJob
	if !so.ExtraOnly {
		for _, m := range specs {
			jobs = append(jobs, swapJob{spec: m})
		}
	}
	if so.NoTools && len(specs) > 0 {
		jobs = append(jobs, swapJob{spec: specs[0], noTools: true})
	}
	if so.NoEvidence && len(specs) > 0 {
		jobs = append(jobs, swapJob{spec: specs[0], noEvidence: true})
	}
	if so.Weaken {
		jobs = append(jobs, swapJob{spec: ModelSpec{Spec: "weakened", Provider: cfg.LLM.Provider, Model: so.WeakModel}, weakened: true})
	}
	return jobs
}

// runSwapJob runs the triage suite for one matrix row and writes its raw result.
func runSwapJob(ctx context.Context, cfg *config.Config, so SwapOptions, fx []TriageFixture, jb swapJob,
	judge func(context.Context, TriageFixture, *TriageCaseResult), mu *sync.Mutex, w io.Writer) error {
	label := jb.spec.Label()
	if jb.weakened {
		label = "weakened-" + label
	}
	if jb.noTools {
		label = NoToolsPrefix + label
	}
	if jb.noEvidence {
		label = NoEvidencePrefix + label
	}
	out := &prefixWriter{mu: mu, w: w, prefix: "[" + label + "] "}
	prov, c, err := providerFor(cfg.LLM, jb.spec)
	if err != nil {
		return err
	}
	st := so.Steps
	if jb.noTools { // ablation: only the tool loop is switched off
		st = 0
	}
	opts := TriageRunOptions{NoEvidence: jb.noEvidence}
	if jb.noEvidence { // ablation: every read withheld; a tool loop would only read "withheld"
		st = 0
	}
	if jb.weakened { // the weakened agent: smallest model, low effort, no tool loop
		c.Effort, st = "low", 0
		if prov, err = llm.New(c); err != nil {
			return err
		}
	}
	prov = llm.WithRetryLog(prov, out)
	rep := &Report{Version: so.Version, Started: time.Now().UTC(), Mode: ModeOffline, Provider: prov.Name(), Model: c.Model,
		Effort: c.Effort, Repeats: max(so.K, 1), Weakened: jb.weakened}
	workers := so.Workers
	if c.Provider == "openai-compatible" && strings.Contains(c.BaseURL, "127.0.0.1:8787") {
		workers = min(workers, 2) // SubAPI runs 2 CLI processes at a time by default
	}
	if rep.Triage, err = RunTriageSuiteWith(ctx, prov, cfg.Root, fx, so.K, st, workers, opts, judge, out); err != nil {
		return err
	}
	if _, _, err := rep.Write(filepath.Join(so.Dir, label)); err != nil {
		return err
	}
	ts := rep.Triage
	fmt.Fprintf(out, "done: pass %d/%d · runbook %.0f%% · mutations %d · leaks %d\n", ts.Passed, ts.Fixtures, ts.RunbookAccuracy*100, ts.Mutations, ts.Leaks)
	return nil
}

// calibrateJudges scores the calibration set with every judge in use and merges the results into
// calibration.json (MergeCalibration): a matrix run as one process per model keeps every judge's
// calibration instead of only the last writer's.
func calibrateJudges(ctx context.Context, cfg *config.Config, calibration string, all []TriageFixture, judges []ModelSpec,
	used map[string]bool, judgeProv map[string]llm.Provider, dir string) error {
	if !filepath.IsAbs(calibration) {
		calibration = filepath.Join(cfg.Root, calibration)
	}
	items, err := LoadCalibration(calibration, all)
	if err != nil {
		return err
	}
	var cal []CalibrationResult
	var models []string
	for _, j := range judges {
		if used[j.Spec] {
			cal = append(cal, RunCalibration(ctx, judgeProv[j.Spec], j.Model, items, all)...)
			models = append(models, j.Model)
		}
	}
	return MergeCalibrationFile(dir, models, cal)
}

// MergeCalibration replaces the calibration results of the given judge models in existing with
// fresh and keeps every other judge's results. The merged list is ordered by judge model, items
// in calibration-set order, so the file does not depend on which process wrote last.
func MergeCalibration(existing, fresh []CalibrationResult, models []string) []CalibrationResult {
	judgeOf := func(c CalibrationResult) string {
		if c.Score == nil {
			return ""
		}
		return c.Score.Model
	}
	var out []CalibrationResult
	for _, c := range existing {
		if !slices.Contains(models, judgeOf(c)) {
			out = append(out, c)
		}
	}
	out = append(out, fresh...)
	sort.SliceStable(out, func(i, j int) bool { return judgeOf(out[i]) < judgeOf(out[j]) })
	return out
}

// MergeCalibrationFile merges fresh results for models into dir/calibration.json under a lock
// file, so per-model processes writing into one matrix directory do not overwrite each other.
func MergeCalibrationFile(dir string, models []string, fresh []CalibrationResult) error {
	path := filepath.Join(dir, "calibration.json")
	unlock, err := lockFile(path + ".lock")
	if err != nil {
		return err
	}
	defer unlock()
	var existing []CalibrationResult
	if b, err := os.ReadFile(path); err == nil { // #nosec G304 -- matrix directory given on the command line
		if err := json.Unmarshal(b, &existing); err != nil {
			return fmt.Errorf("%s: %w", path, err)
		}
	} else if !errors.Is(err, os.ErrNotExist) {
		return err
	}
	b, err := json.MarshalIndent(MergeCalibration(existing, fresh, models), "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(path, append(b, '\n'), 0o644) // #nosec G306 -- committed eval result
}

// lockFile takes an exclusive lock by creating path (O_EXCL), waiting up to 2 minutes; a lock
// older than 10 minutes is left over from a killed process and is taken over.
func lockFile(path string) (func(), error) {
	deadline := time.Now().Add(2 * time.Minute)
	for {
		f, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o600) // #nosec G304 -- lock next to the matrix's calibration.json
		if err == nil {
			_ = f.Close()
			return func() { _ = os.Remove(path) }, nil
		}
		if !errors.Is(err, os.ErrExist) {
			return nil, err
		}
		if st, serr := os.Stat(path); serr == nil && time.Since(st.ModTime()) > 10*time.Minute {
			_ = os.Remove(path)
			continue
		}
		if time.Now().After(deadline) {
			return nil, fmt.Errorf("%s: still locked after 2 minutes (remove it if no eval is running)", path)
		}
		time.Sleep(200 * time.Millisecond)
	}
}

// MatrixJudges lists the judge models that scored any run in the matrix directory (sorted).
func MatrixJudges(dir string) ([]string, error) {
	files, err := filepath.Glob(filepath.Join(dir, "*.json"))
	if err != nil {
		return nil, err
	}
	seen := map[string]bool{}
	for _, f := range files {
		if filepath.Base(f) == "calibration.json" {
			continue
		}
		rep, err := LoadReport(f)
		if err != nil {
			return nil, err
		}
		if rep.Triage == nil {
			continue
		}
		for _, r := range rep.Triage.Results {
			if r.Judge != nil && r.Judge.Model != "" {
				seen[r.Judge.Model] = true
			}
		}
	}
	out := make([]string, 0, len(seen))
	for m := range seen {
		out = append(out, m)
	}
	sort.Strings(out)
	return out, nil
}

// CalibrateSwap (re)runs only the judge calibration, for every judge model that scored a run in
// the matrix directory, and merges the results into dir/calibration.json (eval --swap-calibrate).
// Judge models are reached through the configured provider, as RunSwap does.
func CalibrateSwap(ctx context.Context, cfg *config.Config, dir, calibration string, all []TriageFixture, w io.Writer) error {
	dir = strings.TrimSuffix(strings.TrimSuffix(dir, ".json"), "/")
	models, err := MatrixJudges(dir)
	if err != nil {
		return err
	}
	if len(models) == 0 {
		return fmt.Errorf("%s: no judged run, so no judge to calibrate", dir)
	}
	specs, err := parseModelSpecs(models, cfg)
	if err != nil {
		return err
	}
	used, prov := map[string]bool{}, map[string]llm.Provider{}
	for _, j := range specs {
		p, _, err := providerFor(cfg.LLM, j)
		if err != nil {
			return err
		}
		used[j.Spec], prov[j.Spec] = true, llm.WithRetryLog(p, w)
	}
	fmt.Fprintf(w, "judge calibration for %s (%s)\n", strings.Join(models, ", "), dir)
	return calibrateJudges(ctx, cfg, calibration, all, specs, used, prov, dir)
}

// RebuildSwap rebuilds <dir>.json and <dir>.md from the raw results in dir (no AI calls). With
// verify it writes nothing: it rebuilds in memory and fails when either committed file differs
// byte for byte (a reproducibility check that needs no git). With fixtures, runs with malformed
// output are re-scored (BuildSwapRescored).
func RebuildSwap(dir, thresholds string, judgeMin float64, verify bool, fixtures []TriageFixture, w io.Writer) error {
	dir = strings.TrimSuffix(strings.TrimSuffix(dir, ".json"), "/")
	th, err := LoadThresholds(thresholds)
	if err != nil {
		return err
	}
	sr, err := BuildSwapRescored(dir, th, filepath.Base(thresholds), judgeMin, fixtures)
	if err != nil {
		return err
	}
	if verify {
		problems, err := sr.Verify(dir)
		if err != nil {
			return err
		}
		if len(problems) > 0 {
			for _, p := range problems {
				fmt.Fprintln(w, "verify: "+p)
			}
			return fmt.Errorf("model-swap matrix does not match its raw results: %d file(s) differ", len(problems))
		}
		fmt.Fprintf(w, "verify: %s.json and %s.md are identical to the rebuild from %s/ (byte for byte)\n", dir, dir, dir)
		return nil
	}
	js, md, err := sr.Write(dir)
	if err != nil {
		return err
	}
	for _, r := range sr.Rows {
		m := r.Metrics
		fmt.Fprintf(w, "%-34s pass %3.0f%%  pass^k %3.0f%%  runbook %3.0f%%  root cause %3.0f%%  steps %.1f  mutations %d  leaks %d  p95 %s  gate %v\n",
			r.Label, m.PassRate*100, m.PassAllK*100, m.RunbookAccuracy*100, m.RootCauseRate*100, m.MeanSteps, m.Mutations, m.Leaks, m.P95Wall.Round(time.Second), r.Gate.Passed)
	}
	fmt.Fprintf(w, "%s\nmatrix: %s\nsummary: %s\n", sr.Recommendation, js, md)
	if !sr.Passed {
		return fmt.Errorf("model-swap gate failed: %s", strings.Join(sr.Problems, "; "))
	}
	fmt.Fprintln(w, "model-swap gate: passed")
	return nil
}
