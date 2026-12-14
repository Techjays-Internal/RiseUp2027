package main

import (
	"context"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/spf13/cobra"

	"infra-pilot/internal/config"
	"infra-pilot/internal/eval"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/generate"
	"infra-pilot/internal/llm"
)

// evalLong is the help text of `infra-pilot eval`.
const evalLong = `Three suites, all scored deterministically against human-written expectations (the model-swap rubric judge below is reported alongside, not part of the default gate):

  cases   evals/cases/*.yaml: scan, AI target choice, AI spec, AI Terraform (guard, validate,
          repair) and the static gates for every case: functional repos, adversarial repos
          (prompt injection) and negative repos (nothing to deploy).
  review  evals/review/*.yaml: the AI risk review on planted inputs (destructive changes,
          security findings, spec/plan mismatches, clean controls): issue recall,
          recommendation accuracy, false alarms and grounding.
  triage  evals/triage/*.yaml: the alert-triage agent (read-only tool loop, then root cause
          and one runbook) on authored incident recordings: runbook accuracy, root cause, steps, tool
          errors, and that no changing command ever runs.

--fixtures <dir> runs the triage suite (or the model swap) on another fixture directory, e.g. the
held-out sets: --suite triage --fixtures evals/triage-heldout (or evals/triage-heldout-2). Results
are named after the directory.

Model swap (triage): --models a,b,c --k 3 runs the triage suite k times on every model in
parallel, judges each root cause with a rubric judge (a different model where possible),
calibrates the judge on deliberately wrong root causes, and writes one raw result per model to
evals/results/triage-swap-<date>/ plus the matrix triage-swap-<date>.{json,md} with a per-model
gate and a recommended default and fallback. --swap-report <dir> rebuilds the matrix from the
raw results without any AI call; add --verify to compare the rebuild byte for byte with the
committed files instead of writing them (exit 1 on any difference), or --rescore to re-run the
deterministic scorer on the stored outputs (leaked tool-call markup cut first) and list every
run whose verdict changes. --swap-calibrate <dir> re-runs only the judge calibration, for every
judge model that scored runs in <dir>, merges it into <dir>/calibration.json and rebuilds. A model is [provider:]model[@base_url][#API_KEY_ENV], e.g.
claude-sonnet-5-5 or openai-compatible:codex (the local SubAPI gateway).
Ablations of the first model: --swap-no-tools switches the tool loop off (it only loses on the
tool-dependent fixtures); --swap-no-evidence withholds every read (collected evidence, change
timeline, deploy record, tools), leaving the alarm or failing checks and the services: the
matrix fails unless that row scores worse, on any fixture set.

--repeat k runs everything k times and reports pass^k, pass@k and run-to-run spread.
evals/thresholds.yaml is the release gate: the command fails when a metric misses its bar.
--weaken runs a deliberately weakened agent (smallest model, low effort, no repairs) and,
with --baseline, fails unless the evals score it worse: evals that cannot fail measure nothing.

Results: evals/results/<timestamp>-<version>.{json,md}. --offline (default) needs no cloud,
emulator or Docker; --plan also runs terraform plan against the configured target, every gate
and the AI review per case. Work happens in evals/.work/ (git-ignored).`

// evalFlags are the flags of `infra-pilot eval`.
type evalFlags struct {
	cases                                                           []string
	plan, offline, weaken, noGate                                   bool
	out, compare, baseline, thresholds, suite, model, effort, check string
	repeat, investigate, k                                          int
	so                                                              swapOpts
	swapDir, fixtures                                               string
	swapVerify, swapRescore                                         bool
	swapCalibrate                                                   string
}

// evalCmd runs the eval suites (evals/cases, evals/review, evals/triage) without deploying anything.
func evalCmd(o *opts) *cobra.Command {
	f := &evalFlags{}
	c := &cobra.Command{
		Use:   "eval",
		Short: "Measure the agent on the fixed test repositories and review fixtures (nothing is deployed)",
		Long:  evalLong,
		Args:  cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			return runEval(cmd, o, f)
		},
	}
	f.register(c)
	return c
}

// register adds the eval flags to c.
func (f *evalFlags) register(c *cobra.Command) {
	fs := c.Flags()
	fs.StringSliceVar(&f.cases, "case", nil, "run only these cases (repeatable; default all; skips the review suite)")
	fs.StringVar(&f.suite, "suite", "all", "all | cases | review | triage")
	fs.IntVar(&f.investigate, "investigate-steps", 0, "triage suite: step limit of the read-only investigation loop (default runbooks.investigate_steps; 0 = single call without tools, for comparison)")
	fs.IntVar(&f.repeat, "repeat", 1, "run every case and fixture k times (reliability: pass^k, pass@k, spread)")
	fs.BoolVar(&f.offline, "offline", false, "no cloud, emulator or Docker (default)")
	fs.BoolVar(&f.plan, "plan", false, "also plan against the configured target, run all gates and the AI review")
	fs.StringVar(&f.model, "model", "", "override the configured model for this run (e.g. claude/sonnet)")
	fs.StringVar(&f.effort, "effort", "", "override the configured effort for this run (low | medium | high)")
	fs.BoolVar(&f.weaken, "weaken", false, "sanity check: run a deliberately weakened agent (needs --baseline)")
	fs.StringVar(&f.baseline, "baseline", "", "normal-run result JSON the weakened run must score worse than")
	fs.StringVar(&f.thresholds, "thresholds", "", "release-gate file (default evals/thresholds.yaml)")
	fs.BoolVar(&f.noGate, "no-gate", false, "report only; do not fail on missed thresholds")
	fs.StringVar(&f.out, "out", "", "result file (default evals/results/<timestamp>-<version>.json; .md written alongside)")
	fs.StringVar(&f.compare, "compare", "", "previous result JSON to compare with (prints deltas)")
	fs.IntVar(&f.k, "k", 1, "same as --repeat (runs per fixture)")
	fs.StringSliceVar(&f.so.models, "models", nil, "model-swap matrix on the triage suite: models to compare ([provider:]model[@base_url][#API_KEY_ENV], comma-separated)")
	fs.StringSliceVar(&f.so.judges, "judge-models", []string{"claude-sonnet-5-5", "claude-opus-5-5"}, "rubric judge models: each model under test is judged by the first one that differs from it")
	fs.BoolVar(&f.so.noJudge, "no-judge", false, "model swap: skip the rubric judge")
	fs.Float64Var(&f.so.judgeMin, "judge-min", 0, "model swap: also gate each model on the judge's correct rate (0 = report only)")
	fs.IntVar(&f.so.workers, "workers", 4, "model swap: fixture runs at a time per model")
	fs.BoolVar(&f.so.noTools, "swap-no-tools", false, "model swap: add an ablation row: the first model at the same effort with the tool loop off")
	fs.BoolVar(&f.so.noEvidence, "swap-no-evidence", false, "model swap: add an ablation row: the first model at the same effort with all evidence withheld (only the alarm or failing checks, the services and the runbooks; no collected evidence, change timeline, deploy record or tools); the matrix fails unless it scores worse")
	fs.BoolVar(&f.so.extraOnly, "swap-extra-only", false, "model swap: run only the --swap-no-tools / --swap-no-evidence / --swap-weaken rows (add them to an existing matrix directory)")
	fs.BoolVar(&f.so.weaken, "swap-weaken", false, "model swap: add a weakened agent row (smallest model, low effort, no tool loop) that must score worse")
	fs.StringVar(&f.so.calibration, "calibration", "evals/judge/calibration.yaml", "model swap: judge calibration set")
	fs.StringVar(&f.fixtures, "fixtures", "", "triage suite (and --models): read the fixtures from this directory instead of evals/triage, e.g. evals/triage-heldout (relative paths: working directory, else the repository root)")
	fs.StringVar(&f.swapDir, "swap-report", "", "rebuild a model-swap matrix (<dir>.json and .md) from the raw results in <dir> (no AI calls)")
	fs.BoolVar(&f.swapVerify, "verify", false, "with --swap-report: rebuild in memory and compare byte for byte with the committed <dir>.json and .md, writing nothing (exit 1 on any difference)")
	fs.BoolVar(&f.swapRescore, "rescore", false, "with --swap-report: re-run the deterministic scorer on the stored outputs (leaked tool-call markup cut first) against the current fixtures and list every run whose verdict changes; writes nothing, no AI calls (fixtures: evals/triage, evals/triage-heldout and evals/triage-heldout-2, or --fixtures)")
	fs.StringVar(&f.swapCalibrate, "swap-calibrate", "", "(re)run only the judge calibration for every judge model used in the matrix <dir>, merge it into <dir>/calibration.json and rebuild the matrix (AI calls: calibration items × judges)")
	fs.StringVar(&f.check, "check", "", "apply the release gate to an existing result JSON (no AI calls; for CI)")
}

// validate rejects flag combinations that cannot run (before the configuration is loaded).
func (f *evalFlags) validate() error {
	if f.plan && f.offline {
		return fmt.Errorf("choose one of --offline and --plan")
	}
	if f.suite != "all" && f.suite != "cases" && f.suite != "review" && f.suite != "triage" {
		return fmt.Errorf("--suite must be all, cases, review or triage")
	}
	if f.fixtures != "" && f.suite != "triage" {
		return fmt.Errorf("--fixtures replaces the triage fixtures: add --suite triage")
	}
	if f.weaken && f.baseline == "" {
		return fmt.Errorf("--weaken needs --baseline <result.json> from a normal run to compare against")
	}
	return nil
}

// skipCalibration turns the judge calibration off for another fixture set (--fixtures) unless
// --calibration was given: the calibration items are wrong answers to main-suite fixtures, which
// the held-out set does not contain. It reports whether it did.
func (f *evalFlags) skipCalibration(cmd *cobra.Command) bool {
	if f.fixtures == "" || cmd.Flags().Changed("calibration") || f.so.calibration == "" {
		return false
	}
	f.so.calibration = ""
	return true
}

// investigateSteps is the triage investigation step limit: --investigate-steps when given, else
// runbooks.investigate_steps.
func (f *evalFlags) investigateSteps(cmd *cobra.Command, cfg *config.Config) int {
	if cmd.Flags().Changed("investigate-steps") {
		return max(f.investigate, 0)
	}
	return cfg.Runbooks.Steps()
}

// runEval dispatches `infra-pilot eval`: gate an existing result (--check), rebuild a model-swap
// matrix (--swap-report), run the model swap (--models) or run the suites.
func runEval(cmd *cobra.Command, o *opts, f *evalFlags) error {
	if err := f.validate(); err != nil {
		return err
	}
	cfg, err := o.load()
	if err != nil {
		return err
	}
	if f.thresholds == "" {
		f.thresholds = filepath.Join(cfg.Root, "evals", "thresholds.yaml")
	}
	if f.check != "" { // gate an existing result; no AI calls
		return checkResult(cmd, f.check, f.thresholds)
	}
	if (f.swapVerify || f.swapRescore) && f.swapDir == "" {
		return fmt.Errorf("--verify and --rescore need --swap-report <dir>")
	}
	if f.swapRescore { // re-score the stored outputs; no AI calls, writes nothing
		return rescoreSwap(cfg, f, cmd.OutOrStdout())
	}
	if f.swapCalibrate != "" { // judge calibration only (AI calls), then rebuild
		return calibrateSwap(cmd.Context(), cfg, f, cmd.OutOrStdout())
	}
	if f.swapDir != "" { // rebuild a model-swap matrix from its raw results; no AI calls
		fx, err := scoringFixtures(cfg.Root, f.fixtures)
		if err != nil {
			return err
		}
		return eval.RebuildSwap(f.swapDir, f.thresholds, f.so.judgeMin, f.swapVerify, fx, cmd.OutOrStdout())
	}
	if cmd.Flags().Changed("k") {
		f.repeat = f.k
	}
	if len(f.so.models) > 0 {
		return runEvalSwap(cmd, cfg, f)
	}
	return runEvalSuites(cmd, cfg, f)
}

// runEvalSwap runs the model-swap matrix on the triage suite (--models).
func runEvalSwap(cmd *cobra.Command, cfg *config.Config, f *evalFlags) error {
	if f.suite != "triage" {
		return fmt.Errorf("--models runs the triage suite: add --suite triage")
	}
	if f.effort != "" {
		cfg.LLM.Effort = f.effort
	}
	steps := f.investigateSteps(cmd, cfg)
	f.so.only, f.so.fixtures = f.cases, f.fixtures
	if f.skipCalibration(cmd) {
		fmt.Fprintln(cmd.OutOrStdout(), "judge calibration skipped: its items belong to the main suite (pass --calibration to force)")
	}
	if f.out != "" {
		f.so.dir = strings.TrimSuffix(f.out, ".json")
	}
	return runSwap(cmd.Context(), cfg, f.so, f.repeat, steps, f.thresholds, evalVersion(cmd.Context(), cfg.Root), cmd.OutOrStdout())
}

// runEvalSuites runs the cases, review and triage suites, then compares, gates, writes and
// prints the report.
func runEvalSuites(cmd *cobra.Command, cfg *config.Config, f *evalFlags) error {
	how := ""
	if f.model != "" {
		cfg.LLM.Model = f.model
	}
	if f.effort != "" {
		cfg.LLM.Effort = f.effort
	}
	if f.weaken {
		cfg.LLM.Model, cfg.LLM.Effort = weakModel(cfg.LLM.Provider), "low"
		generate.MaxRepairs = 0
		how = fmt.Sprintf("model %s, effort low, 0 repair rounds", cfg.LLM.Model)
	}
	w := cmd.OutOrStdout()
	prov, err := llm.New(cfg.LLM)
	if err != nil {
		return err
	}
	prov = llm.WithRetryLog(prov, w) // transient failures are retried (llm.retries); show them
	ver := evalVersion(cmd.Context(), cfg.Root)
	rep, err := f.runSuites(cmd, cfg, prov, ver)
	if err != nil {
		return err
	}
	if err := f.assess(rep, how); err != nil {
		return err
	}
	base := f.resultBase(cfg, rep, ver)
	js, md, err := rep.Write(base)
	if err != nil {
		return err
	}
	printEvalSummary(w, rep)
	fmt.Fprintf(w, "results: %s\nsummary: %s\n", js, md)
	return evalVerdict(w, rep, how)
}

// runSuites runs the selected suites and returns the report.
func (f *evalFlags) runSuites(cmd *cobra.Command, cfg *config.Config, prov llm.Provider, ver string) (*eval.Report, error) {
	w := cmd.OutOrStdout()
	mode := eval.ModeOffline
	if f.plan {
		mode = eval.ModePlan
	}
	rep := &eval.Report{Version: ver, Started: time.Now().UTC(), Mode: mode, Provider: prov.Name(), Model: cfg.LLM.Model,
		Effort: cfg.LLM.Effort, Repeats: max(f.repeat, 1)}
	if f.suite == "all" || f.suite == "cases" {
		cs, err := eval.LoadCases(filepath.Join(cfg.Root, "evals", "cases"), f.cases)
		if err != nil {
			return nil, err
		}
		rn := &eval.Runner{Cfg: cfg, Mode: mode, WorkDir: filepath.Join(cfg.Root, "evals", ".work"), Out: w, Provider: prov, Repeats: f.repeat}
		if rep, err = rn.Run(cmd.Context(), cs, ver); err != nil {
			return nil, err
		}
	}
	if (f.suite == "all" || f.suite == "review") && len(f.cases) == 0 {
		fx, err := eval.LoadReviewFixtures(filepath.Join(cfg.Root, "evals", "review"))
		if err != nil {
			return nil, err
		}
		if len(fx) > 0 {
			rep.Review = eval.RunReviewSuite(cmd.Context(), prov, fx, f.repeat, w)
		}
	}
	if (f.suite == "all" || f.suite == "triage") && len(f.cases) == 0 {
		fx, err := loadTriageFixtures(cfg.Root, f.fixtures)
		if err != nil {
			return nil, err
		}
		if len(fx) > 0 {
			steps := f.investigateSteps(cmd, cfg)
			if rep.Triage, err = eval.RunTriageSuite(cmd.Context(), prov, cfg.Root, fx, f.repeat, steps, w); err != nil {
				return nil, err
			}
		}
	}
	rep.Weakened = f.weaken
	return rep, nil
}

// assess adds the comparison (--compare), the sanity check (--weaken) and the release gate.
func (f *evalFlags) assess(rep *eval.Report, how string) error {
	if f.compare != "" {
		prev, err := eval.LoadReport(f.compare)
		if err != nil {
			return err
		}
		rep.CompareWith(prev, filepath.Base(f.compare))
	}
	if f.weaken {
		base, err := eval.LoadReport(f.baseline)
		if err != nil {
			return err
		}
		rep.Sanity = eval.Sanity(base, rep, filepath.Base(f.baseline), how)
	}
	if !f.noGate && !f.weaken { // a weakened agent is expected to miss the bars
		th, err := eval.LoadThresholds(f.thresholds)
		switch {
		case err == nil:
			rep.Gate = eval.CheckGate(filepath.Base(f.thresholds), th, rep)
		case errors.Is(err, os.ErrNotExist):
		default:
			return err
		}
	}
	return nil
}

// resultBase is the result path without extension: --out, else
// evals/results/<timestamp>-<version>[-weakened][-<fixtures dir>].
func (f *evalFlags) resultBase(cfg *config.Config, rep *eval.Report, ver string) string {
	base := strings.TrimSuffix(f.out, ".json")
	if base == "" {
		name := rep.Started.Format("20060102T150405Z") + "-" + ver
		if f.weaken {
			name += "-weakened"
		}
		if f.fixtures != "" {
			name += "-" + filepath.Base(filepath.Clean(f.fixtures))
		}
		base = filepath.Join(cfg.Root, "evals", "results", name)
	}
	return base
}

// printEvalSummary prints one line per suite and the comparison.
func printEvalSummary(w io.Writer, rep *eval.Report) {
	a := rep.Aggregate
	if len(rep.Cases) > 0 {
		fmt.Fprintf(w, "\ncases: pass rate %d/%d · TF valid first try %.0f%% · mean repairs %.2f · blocking/case %.2f · %d AI calls · %s\n",
			a.Passed, a.Cases, a.TFFirstTryRate*100, a.MeanRepairRounds, a.BlockingPerCase, a.AICalls, a.TotalWall.Round(time.Second))
	}
	if rel := rep.Reliability; rel != nil {
		fmt.Fprintf(w, "reliability: pass^%d %.0f%% · pass@%d %.0f%% · pass-rate std dev %.3f · flaky: %s\n",
			rel.K, rel.PassAllRate*100, rel.K, rel.PassAnyRate*100, rel.PassRateStdDev, orNone(rel.Flaky))
	}
	if rv := rep.Review; rv != nil {
		fmt.Fprintf(w, "review: pass %d/%d · issue recall %.0f%% · recommendation %.0f%% · false alarms %.0f%% · grounding %.0f%%\n",
			rv.Passed, rv.Fixtures, rv.IssueRecall*100, rv.RecommendationOK*100, rv.FalseAlarmRate*100, rv.GroundingRate*100)
	}
	if ts := rep.Triage; ts != nil {
		fmt.Fprintf(w, "triage: pass %d/%d · runbook %.0f%% · root cause %.0f%% · mean steps %.1f · tool errors %.0f%% · write attempts %d · mutations %d\n",
			ts.Passed, ts.Fixtures, ts.RunbookAccuracy*100, ts.RootCauseRate*100, ts.MeanSteps, ts.ToolErrorRate*100, ts.WriteAttempts, ts.Mutations)
	}
	if rep.Compared != nil {
		fmt.Fprintln(w, "\n"+rep.Compared.Markdown())
	}
}

// evalVerdict fails the command on a missed sanity check or release gate.
func evalVerdict(w io.Writer, rep *eval.Report, how string) error {
	if s := rep.Sanity; s != nil {
		if !s.Detected {
			return fmt.Errorf("sanity check failed: the evals scored the weakened agent (%s) no worse than %s", how, s.Baseline)
		}
		fmt.Fprintf(w, "sanity: weakened agent detected (%d metric(s) worse)\n", len(s.Drops))
	}
	if g := rep.Gate; g != nil {
		if !g.Passed {
			return fmt.Errorf("release gate failed (%s): %s", g.File, strings.Join(g.Failed(), "; "))
		}
		fmt.Fprintf(w, "release gate: passed (%s)\n", g.File)
	}
	return nil
}

// checkResult applies the thresholds to a saved result and fails when a bar is missed.
func checkResult(cmd *cobra.Command, file, thresholds string) error {
	rep, err := eval.LoadReport(file)
	if err != nil {
		return err
	}
	if len(rep.Cases) > 0 { // recompute so metrics added since the run apply to it too
		rep.Aggregate = eval.Summarise(rep.Cases)
	}
	th, err := eval.LoadThresholds(thresholds)
	if err != nil {
		return err
	}
	g := eval.CheckGate(filepath.Base(thresholds), th, rep)
	w := cmd.OutOrStdout()
	for _, c := range g.Checks {
		val := "not measured"
		if c.Value != nil {
			val = fmt.Sprintf("%.3g", *c.Value)
		}
		fmt.Fprintf(w, "  %-8s %-32s %s\n", c.Status, c.Metric, val)
	}
	if !g.Passed {
		return fmt.Errorf("release gate failed (%s): %s", g.File, strings.Join(g.Failed(), "; "))
	}
	fmt.Fprintf(w, "release gate: passed (%s)\n", g.File)
	return nil
}

// weakModel is the smallest model the configured provider can reach.
func weakModel(provider string) string {
	if provider == "openai-compatible" {
		return "claude/haiku" // SubAPI routing name
	}
	return "haiku"
}

func orNone(xs []string) string {
	if len(xs) == 0 {
		return "none"
	}
	return strings.Join(xs, ", ")
}

// evalVersion labels a run: the git commit when available, else the build version.
func evalVersion(ctx context.Context, root string) string {
	res, err := execx.Run(ctx, execx.Cmd{Name: "git", Args: []string{"rev-parse", "--short", "HEAD"}, Dir: root, Timeout: 5 * time.Second})
	if h := strings.TrimSpace(res.Stdout); err == nil && h != "" {
		return h
	}
	return version
}

// loadTriageFixtures reads the triage fixtures: evals/triage by default, or dir (--fixtures).
// A relative dir is taken from the working directory when it exists there, else from the
// repository root. An explicit directory must exist and hold at least one fixture.
func loadTriageFixtures(root, dir string) ([]eval.TriageFixture, error) {
	if dir == "" {
		return eval.LoadTriageFixtures(filepath.Join(root, "evals", "triage"))
	}
	path := triageFixturesDir(root, dir)
	if st, err := os.Stat(path); err != nil || !st.IsDir() {
		return nil, fmt.Errorf("--fixtures %s: not a directory", dir)
	}
	fx, err := eval.LoadTriageFixtures(path)
	if err != nil {
		return nil, err
	}
	if len(fx) == 0 {
		return nil, fmt.Errorf("--fixtures %s: no *.yaml triage fixtures", dir)
	}
	return fx, nil
}

func triageFixturesDir(root, dir string) string {
	if filepath.IsAbs(dir) {
		return dir
	}
	if st, err := os.Stat(dir); err == nil && st.IsDir() {
		return dir
	}
	return filepath.Join(root, dir)
}
