package main

import (
	"context"
	"fmt"
	"io"
	"path/filepath"
	"time"

	"infra-pilot/internal/config"
	"infra-pilot/internal/eval"
)

// swapOpts are the model-swap matrix flags of `infra-pilot eval`.
type swapOpts struct {
	models      []string // --models
	judges      []string // --judge-models: the first that differs from the model under test judges it
	noJudge     bool
	judgeMin    float64
	workers     int
	weaken      bool // also run a weakened agent row
	extraOnly   bool // run only the ablation / weakened rows (the full rows already exist)
	noTools     bool // also run the first model with the tool loop off (same effort): ablation row
	noEvidence  bool // also run the first model with every read withheld (same effort): ablation row
	dir         string
	calibration string
	only        []string // --case: only these triage fixtures (smoke runs)
	fixtures    string   // --fixtures: fixture directory (default evals/triage)
}

// runSwap loads the triage fixtures and runs the model-swap matrix (eval.RunSwap): the triage
// suite on every model, the rubric judge and its calibration, the raw results and the matrix.
func runSwap(ctx context.Context, cfg *config.Config, so swapOpts, k, steps int, thresholds, ver string, w io.Writer) error {
	all, err := loadTriageFixtures(cfg.Root, so.fixtures)
	if err != nil {
		return err
	}
	dir := so.dir
	if dir == "" {
		dir = filepath.Join(cfg.Root, "evals", "results", swapDirName(so.fixtures, time.Now()))
	}
	return eval.RunSwap(ctx, cfg, all, so.options(cfg, dir, k, steps, thresholds, ver), w)
}

// options maps the flags onto eval.SwapOptions.
func (so swapOpts) options(cfg *config.Config, dir string, k, steps int, thresholds, ver string) eval.SwapOptions {
	return eval.SwapOptions{
		Models: so.models, Judges: so.judges, NoJudge: so.noJudge, JudgeMin: so.judgeMin, Workers: so.workers,
		Weaken: so.weaken, WeakModel: weakTriageModel(cfg.LLM.Provider), ExtraOnly: so.extraOnly, NoTools: so.noTools, NoEvidence: so.noEvidence,
		Dir: dir, Calibration: so.calibration, Only: so.only, K: k, Steps: steps, Thresholds: thresholds, Version: ver,
	}
}

// weakTriageModel is the weakened agent's model (as weakModel, in the claude-code naming).
func weakTriageModel(provider string) string {
	if provider == "claude-code" || provider == "anthropic" {
		return "claude-haiku-5-5"
	}
	return weakModel(provider)
}

// swapDirName names a model-swap result directory: triage-swap-<date> for the default fixtures,
// <fixture dir>-swap-<date> otherwise (so a held-out run never overwrites the tuning-suite matrix).
func swapDirName(fixtures string, now time.Time) string {
	base := "triage"
	if fixtures != "" {
		base = filepath.Base(filepath.Clean(fixtures))
	}
	return base + "-swap-" + now.Format("20060102")
}

// rescoreSwap re-scores a matrix's stored outputs (eval --swap-report <dir> --rescore): fixtures
// from --fixtures, else the main suite and both held-out sets together (matched by name).
func rescoreSwap(cfg *config.Config, f *evalFlags, w io.Writer) error {
	fx, err := scoringFixtures(cfg.Root, f.fixtures)
	if err != nil {
		return err
	}
	rr, err := eval.RescoreSwap(f.swapDir, fx)
	if err != nil {
		return err
	}
	rr.Print(w)
	return nil
}

// calibrateSwap runs the judge calibration for every judge model of a matrix
// (eval --swap-calibrate <dir>), merges it into <dir>/calibration.json and rebuilds the matrix.
func calibrateSwap(ctx context.Context, cfg *config.Config, f *evalFlags, w io.Writer) error {
	if f.so.calibration == "" {
		return fmt.Errorf("--swap-calibrate needs a calibration set (--calibration)")
	}
	all, err := loadTriageFixtures(cfg.Root, "")
	if err != nil {
		return err
	}
	dir := f.swapCalibrate
	if err := eval.CalibrateSwap(ctx, cfg, dir, f.so.calibration, all, w); err != nil {
		return err
	}
	fx, err := scoringFixtures(cfg.Root, f.fixtures)
	if err != nil {
		return err
	}
	return eval.RebuildSwap(dir, f.thresholds, f.so.judgeMin, false, fx, w)
}

// scoringFixtures are the fixtures a stored matrix is re-scored against (matched by name):
// --fixtures when given, else the main suite and both held-out sets together.
func scoringFixtures(root, fixtures string) ([]eval.TriageFixture, error) {
	dirs := []string{"evals/triage", "evals/triage-heldout", "evals/triage-heldout-2"}
	if fixtures != "" {
		dirs = []string{fixtures}
	}
	var fx []eval.TriageFixture
	for _, d := range dirs {
		x, err := loadTriageFixtures(root, d)
		if err != nil {
			return nil, err
		}
		fx = append(fx, x...)
	}
	return fx, nil
}
