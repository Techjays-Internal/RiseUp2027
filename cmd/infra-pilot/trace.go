package main

import (
	"fmt"
	"io"
	"os"
	"path/filepath"

	"github.com/spf13/cobra"

	"infra-pilot/internal/trace"
)

func traceCmd(o *opts) *cobra.Command {
	var asJSON bool
	cmd := &cobra.Command{
		Use:   "trace [app]",
		Args:  cobra.MaximumNArgs(1),
		Short: "Show the step-by-step trace of a run: stages, model calls, tool calls, approvals",
		Long: `Show the step-by-step trace of a run (trace.jsonl in the run directory): every stage,
model call (purpose, model, tokens, cost), tool process (terraform, docker, aws, kubectl,
checkov, trivy, ...), approval and self-healing round, in order, with totals at the end.

  infra-pilot trace shop                     the latest run that has a trace
  infra-pilot trace shop --run 20261204T101500Z
  infra-pilot trace shop --json              the raw JSON lines

Secrets are redacted; prompts and responses are summarised (first 300 characters). Set
INFRA_PILOT_TRACE_FULL=1 during a run to also keep full prompts and responses in trace/.`,
		RunE: func(cmd *cobra.Command, args []string) error {
			o.useArg(args)
			if o.argErr != nil {
				return o.argErr
			}
			c, err := o.load()
			if err != nil {
				return err
			}
			if err := o.resolveApp(); err != nil {
				return err
			}
			// Not o.pipeline: reading a trace must not truncate last.log.
			runs := filepath.Join(c.Root, ".infra-pilot", "runs", o.app)
			dir := trace.Latest(runs)
			if o.run != "" {
				dir = filepath.Join(runs, o.run)
			}
			if dir == "" {
				return fmt.Errorf("no traced runs for %s yet", o.app)
			}
			return showTrace(cmd.OutOrStdout(), dir, asJSON)
		},
	}
	appFlags(cmd, o, false)
	cmd.Flags().StringVar(&o.run, "run", "", "run id (default: the latest run with a trace)")
	cmd.Flags().BoolVar(&asJSON, "json", false, "print the raw JSON lines")
	return cmd
}

// showTrace prints the trace of the run in dir.
func showTrace(w io.Writer, dir string, asJSON bool) error {
	path := filepath.Join(dir, trace.File)
	if asJSON {
		b, err := os.ReadFile(path)
		if err != nil {
			return fmt.Errorf("no trace for run %s: %w", filepath.Base(dir), err)
		}
		_, err = w.Write(b)
		return err
	}
	events, err := trace.Read(path)
	if err != nil {
		return fmt.Errorf("no trace for run %s: %w", filepath.Base(dir), err)
	}
	fmt.Fprintf(w, "\n  Trace %s  (%s)\n\n", filepath.Base(dir), path)
	trace.Timeline(w, events)
	return nil
}
