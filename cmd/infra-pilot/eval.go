package main

import (
	"context"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/spf13/cobra"

	"infra-pilot/internal/eval"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/generate"
	"infra-pilot/internal/llm"
)

// evalCmd runs the eval suites (evals/cases, evals/review, evals/triage) without deploying anything.
func evalCmd(o *opts) *cobra.Command {
	var cases []string
	var plan, offline, weaken, noGate bool
	var out, compare, baseline, thresholds, suite, model, effort, check string
	var repeat, investigate int
	c := &cobra.Command{
		Use:   "eval",
		Short: "Measure the agent on the fixed test repositories and review fixtures (nothing is deployed)",
		Long: `Two suites, both scored deterministically against human-written expectations:

  cases   evals/cases/*.yaml: scan, AI target choice, AI spec, AI Terraform (guard, validate,
          repair) and the static gates for every case: functional repos, adversarial repos
          (prompt injection) and negative repos (nothing to deploy).
  review  evals/review/*.yaml: the AI risk review on planted inputs (destructive changes,
          security findings, spec/plan mismatches, clean controls): issue recall,
          recommendation accuracy, false alarms and grounding.
  triage  evals/triage/*.yaml: the alert-triage agent (read-only tool loop, then root cause
          and one runbook) on recorded incidents: runbook accuracy, root cause, steps, tool
          errors, and that no changing command ever runs.

--repeat k runs everything k times and reports pass^k, pass@k and run-to-run spread.
evals/thresholds.yaml is the release gate: the command fails when a metric misses its bar.
--weaken runs a deliberately weakened agent (smallest model, low effort, no repairs) and,
with --baseline, fails unless the evals score it worse: evals that cannot fail measure nothing.

Results: evals/results/<timestamp>-<version>.{json,md}. --offline (default) needs no cloud,
emulator or Docker; --plan also runs terraform plan against the configured target, every gate
and the AI review per case. Work happens in evals/.work/ (git-ignored).`,
		Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			if plan && offline {
				return fmt.Errorf("choose one of --offline and --plan")
			}
			if suite != "all" && suite != "cases" && suite != "review" && suite != "triage" {
				return fmt.Errorf("--suite must be all, cases, review or triage")
			}
			if weaken && baseline == "" {
				return fmt.Errorf("--weaken needs --baseline <result.json> from a normal run to compare against")
			}
			cfg, err := o.load()
			if err != nil {
				return err
			}
			if thresholds == "" {
				thresholds = filepath.Join(cfg.Root, "evals", "thresholds.yaml")
			}
			if check != "" { // gate an existing result; no AI calls
				return checkResult(cmd, check, thresholds)
			}
			how := ""
			if model != "" {
				cfg.LLM.Model = model
			}
			if effort != "" {
				cfg.LLM.Effort = effort
			}
			if weaken {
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
			mode := eval.ModeOffline
			if plan {
				mode = eval.ModePlan
			}
			rep := &eval.Report{Version: ver, Started: time.Now().UTC(), Mode: mode, Provider: prov.Name(), Model: cfg.LLM.Model,
				Effort: cfg.LLM.Effort, Repeats: max(repeat, 1)}
			if suite == "all" || suite == "cases" {
				cs, err := eval.LoadCases(filepath.Join(cfg.Root, "evals", "cases"), cases)
				if err != nil {
					return err
				}
				rn := &eval.Runner{Cfg: cfg, Mode: mode, WorkDir: filepath.Join(cfg.Root, "evals", ".work"), Out: w, Provider: prov, Repeats: repeat}
				if rep, err = rn.Run(cmd.Context(), cs, ver); err != nil {
					return err
				}
			}
			if (suite == "all" || suite == "review") && len(cases) == 0 {
				fx, err := eval.LoadReviewFixtures(filepath.Join(cfg.Root, "evals", "review"))
				if err != nil {
					return err
				}
				if len(fx) > 0 {
					rep.Review = eval.RunReviewSuite(cmd.Context(), prov, fx, repeat, w)
				}
			}
			if (suite == "all" || suite == "triage") && len(cases) == 0 {
				fx, err := eval.LoadTriageFixtures(filepath.Join(cfg.Root, "evals", "triage"))
				if err != nil {
					return err
				}
				if len(fx) > 0 {
					steps := cfg.Runbooks.Steps()
					if cmd.Flags().Changed("investigate-steps") {
						steps = max(investigate, 0)
					}
					if rep.Triage, err = eval.RunTriageSuite(cmd.Context(), prov, cfg.Root, fx, repeat, steps, w); err != nil {
						return err
					}
				}
			}
			rep.Weakened = weaken
			if compare != "" {
				prev, err := eval.LoadReport(compare)
				if err != nil {
					return err
				}
				rep.CompareWith(prev, filepath.Base(compare))
			}
			if weaken {
				base, err := eval.LoadReport(baseline)
				if err != nil {
					return err
				}
				rep.Sanity = eval.Sanity(base, rep, filepath.Base(baseline), how)
			}
			if !noGate && !weaken { // a weakened agent is expected to miss the bars
				th, err := eval.LoadThresholds(thresholds)
				switch {
				case err == nil:
					rep.Gate = eval.CheckGate(filepath.Base(thresholds), th, rep)
				case errors.Is(err, os.ErrNotExist):
				default:
					return err
				}
			}
			base := strings.TrimSuffix(out, ".json")
			if base == "" {
				name := rep.Started.Format("20060102T150405Z") + "-" + ver
				if weaken {
					name += "-weakened"
				}
				base = filepath.Join(cfg.Root, "evals", "results", name)
			}
			js, md, err := rep.Write(base)
			if err != nil {
				return err
			}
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
			fmt.Fprintf(w, "results: %s\nsummary: %s\n", js, md)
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
		},
	}
	c.Flags().StringSliceVar(&cases, "case", nil, "run only these cases (repeatable; default all; skips the review suite)")
	c.Flags().StringVar(&suite, "suite", "all", "all | cases | review | triage")
	c.Flags().IntVar(&investigate, "investigate-steps", 0, "triage suite: step limit of the read-only investigation loop (default runbooks.investigate_steps; 0 = single call without tools, for comparison)")
	c.Flags().IntVar(&repeat, "repeat", 1, "run every case and fixture k times (reliability: pass^k, pass@k, spread)")
	c.Flags().BoolVar(&offline, "offline", false, "no cloud, emulator or Docker (default)")
	c.Flags().BoolVar(&plan, "plan", false, "also plan against the configured target, run all gates and the AI review")
	c.Flags().StringVar(&model, "model", "", "override the configured model for this run (e.g. claude/sonnet)")
	c.Flags().StringVar(&effort, "effort", "", "override the configured effort for this run (low | medium | high)")
	c.Flags().BoolVar(&weaken, "weaken", false, "sanity check: run a deliberately weakened agent (needs --baseline)")
	c.Flags().StringVar(&baseline, "baseline", "", "normal-run result JSON the weakened run must score worse than")
	c.Flags().StringVar(&thresholds, "thresholds", "", "release-gate file (default evals/thresholds.yaml)")
	c.Flags().BoolVar(&noGate, "no-gate", false, "report only; do not fail on missed thresholds")
	c.Flags().StringVar(&out, "out", "", "result file (default evals/results/<timestamp>-<version>.json; .md written alongside)")
	c.Flags().StringVar(&compare, "compare", "", "previous result JSON to compare with (prints deltas)")
	c.Flags().StringVar(&check, "check", "", "apply the release gate to an existing result JSON (no AI calls; for CI)")
	return c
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
