package main

import (
	"strings"
	"testing"

	"github.com/spf13/cobra"

	"infra-pilot/internal/config"
)

// TestSwapNoEvidenceFlag: --swap-no-evidence reaches eval.SwapOptions.NoEvidence (and only it),
// alone or with the other ablation flags.
func TestSwapNoEvidenceFlag(t *testing.T) {
	cfg := &config.Config{}
	cfg.LLM.Provider = "claude-code"
	for _, c := range []struct {
		args                         []string
		noEvidence, noTools, extraOn bool
	}{
		{[]string{"--models", "claude-opus-5-5"}, false, false, false},
		{[]string{"--models", "claude-opus-5-5", "--swap-no-evidence"}, true, false, false},
		{[]string{"--models", "claude-opus-5-5", "--swap-no-evidence", "--swap-no-tools", "--swap-extra-only"}, true, true, true},
	} {
		f := &evalFlags{}
		cmd := &cobra.Command{Use: "eval"}
		f.register(cmd)
		if err := cmd.Flags().Parse(c.args); err != nil {
			t.Fatal(err)
		}
		so := f.so.options(cfg, "/tmp/x", 3, 10, "thresholds.yaml", "v")
		if so.NoEvidence != c.noEvidence || so.NoTools != c.noTools || so.ExtraOnly != c.extraOn || so.K != 3 || so.Steps != 10 || len(so.Models) != 1 {
			t.Errorf("%v: %+v", c.args, so)
		}
	}
}

// TestHeldoutSkipsCalibration: --fixtures turns the main-suite judge calibration off unless
// --calibration is given, so the documented held-out command runs as written.
func TestHeldoutSkipsCalibration(t *testing.T) {
	for _, c := range []struct {
		args    []string
		skipped bool
		want    string
	}{
		{[]string{"--models", "m"}, false, "evals/judge/calibration.yaml"},
		{[]string{"--models", "m", "--fixtures", "evals/triage-heldout"}, true, ""},
		{[]string{"--models", "m", "--fixtures", "evals/triage-heldout", "--calibration", "x.yaml"}, false, "x.yaml"},
		{[]string{"--models", "m", "--fixtures", "evals/triage-heldout", "--calibration", ""}, false, ""},
	} {
		f := &evalFlags{}
		cmd := &cobra.Command{Use: "eval"}
		f.register(cmd)
		if err := cmd.Flags().Parse(c.args); err != nil {
			t.Fatal(err)
		}
		if got := f.skipCalibration(cmd); got != c.skipped || f.so.calibration != c.want {
			t.Errorf("%v: skipped %v calibration %q, want %v %q", c.args, got, f.so.calibration, c.skipped, c.want)
		}
	}
}

// TestRescoreAndCalibrateFlags: --rescore and --swap-calibrate parse, and the re-score fixtures
// are the main suite plus both held-out sets unless --fixtures names one directory.
func TestRescoreAndCalibrateFlags(t *testing.T) {
	f := &evalFlags{}
	cmd := &cobra.Command{Use: "eval"}
	f.register(cmd)
	if err := cmd.Flags().Parse([]string{"--swap-report", "d", "--rescore", "--swap-calibrate", "d2"}); err != nil {
		t.Fatal(err)
	}
	if !f.swapRescore || f.swapDir != "d" || f.swapCalibrate != "d2" {
		t.Fatalf("flags %+v", f)
	}
	all, err := scoringFixtures("../..", "")
	if err != nil {
		t.Fatal(err)
	}
	main, err := scoringFixtures("../..", "evals/triage")
	if err != nil {
		t.Fatal(err)
	}
	heldout, heldout2 := 0, 0
	for _, x := range all {
		switch {
		case strings.HasPrefix(x.Name, "heldout-"):
			heldout++
		case strings.HasPrefix(x.Name, "h2-"):
			heldout2++
		}
	}
	if heldout == 0 || heldout2 == 0 || len(all) != len(main)+heldout+heldout2 {
		t.Fatalf("all %d, main %d, held-out %d, held-out-2 %d", len(all), len(main), heldout, heldout2)
	}
}
