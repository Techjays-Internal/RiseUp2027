package main

import (
	"context"
	"errors"
	"fmt"
	"io"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"time"

	tea "github.com/charmbracelet/bubbletea"
	"github.com/spf13/cobra"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/config"
	"infra-pilot/internal/pipeline"
	"infra-pilot/internal/report"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/term"
	"infra-pilot/internal/tui"
)

const (
	defaultConfigName = "infra-pilot.yaml"
	awsConfigName     = "infra-pilot.aws.yaml"
)

func uiCmd(o *opts) *cobra.Command {
	var aws bool
	cmd := &cobra.Command{
		Use:   "ui",
		Args:  cobra.NoArgs,
		Short: "Full-screen terminal UI: deployments, live runs, on-screen approval and results",
		Long: `ui opens a full-screen terminal UI. It lists deployments with their last run, runs deploy and
destroy in-process with live stage progress, shows the approval screen (plan, checks, AI review)
where you approve by typing yes, and the health and route checks of the result.

The badge at the top shows whether commands use the local emulators (infra-pilot.yaml) or the
real AWS account (infra-pilot.aws.yaml); press a on the home screen to switch.

deploy, apply and destroy open the same UI for a single run on an interactive terminal
(--plain or INFRA_PILOT_PLAIN=1 for line output).`,
		RunE: func(cmd *cobra.Command, _ []string) error {
			if !approval.IsTerminal(os.Stdin) || !approval.IsTerminal(os.Stdout) {
				return errors.New("ui needs an interactive terminal")
			}
			def, awsPath, startAWS, err := uiConfigs(o.configPath)
			if err != nil {
				return err
			}
			c, err := config.Load(def)
			if err != nil {
				return err
			}
			m := tui.New(tui.Options{
				Context: cmd.Context(), Root: c.Root, ConfigPath: def, AWSConfigPath: awsPath,
				StartAWS: startAWS || aws, Runner: uiRunner(o.verbose), Open: report.Open, PlanText: planText,
			})
			final, err := tea.NewProgram(m, programOptions(cmd)...).Run()
			if fm, ok := final.(tui.Model); ok && fm.Running() {
				fmt.Fprintln(cmd.ErrOrStderr(), "  stopping the run…")
				if !fm.Wait(30 * time.Second) {
					fmt.Fprintln(cmd.ErrOrStderr(), "  the run did not stop within 30s; check `infra-pilot status`")
				}
			}
			if errors.Is(err, tea.ErrProgramKilled) || errors.Is(err, context.Canceled) {
				return nil
			}
			return err
		},
	}
	cmd.Flags().BoolVar(&aws, "aws", false, "start in real-AWS mode ("+awsConfigName+"); the launcher script also accepts --aws")
	return cmd
}

// uiConfigs finds the default and real-AWS configs. The launcher passes --config with either
// file (it turns --aws into --config infra-pilot.aws.yaml), so both are looked up side by side.
func uiConfigs(configPath string) (def, aws string, startAWS bool, err error) {
	if configPath == "" {
		if configPath, err = config.Find("."); err != nil {
			return "", "", false, err
		}
	}
	configPath, _ = filepath.Abs(configPath)
	dir := filepath.Dir(configPath)
	def, aws = configPath, filepath.Join(dir, awsConfigName)
	if filepath.Base(configPath) == awsConfigName {
		startAWS = true
		def = filepath.Join(dir, defaultConfigName)
		if !fileExists(def) {
			def = configPath
		}
	}
	if !fileExists(aws) {
		aws = ""
	}
	return def, aws, startAWS, nil
}

func fileExists(p string) bool { _, err := os.Stat(p); return err == nil }

// programOptions: the alternate screen, and the mouse wheel for the log pane and the viewers
// (hold Option, or Shift in most Linux terminals, to select text with the mouse).
func programOptions(cmd *cobra.Command) []tea.ProgramOption {
	return []tea.ProgramOption{tea.WithAltScreen(), tea.WithMouseCellMotion(), tea.WithContext(cmd.Context())}
}

// planText renders the plan of a run as `infra-pilot show --section plan` does (plan.txt, else
// the plan.json changes); the UI uses it when plan.txt is not written.
func planText(configPath, app, runID string) (string, error) {
	c, err := config.Load(configPath)
	if err != nil {
		return "", err
	}
	p := pipeline.New(c, app, io.Discard)
	r, err := p.LoadRun(runID)
	if err != nil {
		return "", err
	}
	s, _ := spec.Load(p.SpecPath()) // shown even if it no longer validates
	return report.Text(p.ReportInput(r, s), "plan")
}

// uiRunner runs the same deploy and destroy flows as the CLI commands, in-process, with the
// concise output going to the UI's log pane and approval asked on the approval screen.
func uiRunner(verbose bool) tui.Runner {
	return func(ctx context.Context, req tui.Request, h tui.Hooks) (string, error) {
		o := &opts{configPath: req.ConfigPath, env: "dev", target: "auto", maxRemediations: -1, verbose: verbose}
		o.useArg([]string{req.Target})
		return runAction(ctx, o, req.Action, h)
	}
}

// runAction runs one flow for the full-screen UI with the UI's hooks; it returns last.log.
func runAction(ctx context.Context, o *opts, a tui.Action, h tui.Hooks) (string, error) {
	o.events, o.approve, o.decideStop = h.Event, h.Approve, h.DecideStop
	cmd := &cobra.Command{}
	cmd.SetOut(h.Log)
	cmd.SetErr(h.Log)
	cmd.SetContext(ctx)
	lastLog = ""
	var err error
	switch a {
	case tui.ActionDeploy:
		_, _, err = deploy(cmd, o)
	case tui.ActionApply:
		_, _, err = applyLatest(cmd, o)
	case tui.ActionDestroy:
		_, _, err = destroy(cmd, o)
	case tui.ActionTriage:
		err = runTriage(cmd, o, nil)
	default:
		err = fmt.Errorf("unknown action %q", a)
	}
	return lastLog, err
}

// errStopped is returned when the full-screen run was stopped before it finished (like Ctrl+C).
var errStopped = errors.New("stopped before the run finished")

// runFullScreen runs deploy, apply or destroy in the full-screen UI: straight into the run view,
// the approval screen (typed yes) and the result. The command's flags (--env, --target,
// --redraft, --run, …) apply as on the command line. The result box is printed again after the
// UI closes so it stays in the scrollback; the exit code is that of the run.
func runFullScreen(cmd *cobra.Command, o *opts, a tui.Action) error {
	def, awsPath, startAWS, err := uiConfigs(o.configPath)
	if err != nil {
		return err
	}
	c, err := config.Load(def)
	if err != nil {
		return err
	}
	target := o.app
	if target == "" {
		target = o.repo
	}
	runOpts := *o // the flags of this command; the runner adds the UI hooks
	m := tui.New(tui.Options{
		Context: cmd.Context(), Root: c.Root, ConfigPath: def, AWSConfigPath: awsPath, StartAWS: startAWS,
		RealAWS: !c.Targets.AWS.Emulator && !c.Targets.AWS.Disabled && c.Targets.AWS.Region != "",
		Runner: func(ctx context.Context, _ tui.Request, h tui.Hooks) (string, error) {
			ro := runOpts
			return runAction(ctx, &ro, a, h)
		},
		Open: report.Open, Start: &tui.Request{Action: a, Target: target}, Single: true, Color: term.ColorEnabled(os.Stdout),
		PlanText: planText,
	})
	final, err := tea.NewProgram(m, programOptions(cmd)...).Run()
	fm, _ := final.(tui.Model)
	if fm.Running() {
		fmt.Fprintln(cmd.ErrOrStderr(), "  stopping the run…")
		if !fm.Wait(30 * time.Second) {
			fmt.Fprintln(cmd.ErrOrStderr(), "  the run did not stop within 30s; check `infra-pilot status`")
		}
		if ctxErr := cmd.Context().Err(); ctxErr != nil {
			return ctxErr
		}
		return errStopped
	}
	if err != nil && !errors.Is(err, tea.ErrProgramKilled) && !errors.Is(err, context.Canceled) {
		return err
	}
	return afterFullScreen(cmd.OutOrStdout(), fm.Result(), fm.RunErr(), fm.LogPath(), fm.Elapsed(), startAWS)
}

// afterFullScreen leaves the result box and the path of last.log in the scrollback and returns
// the run's error (marked as shown when the box said it).
func afterFullScreen(w io.Writer, res *pipeline.Result, runErr error, logPath string, elapsed time.Duration, aws bool) error {
	logLine := ""
	if logPath != "" {
		logLine = "  Full log: " + (&url.URL{Scheme: "file", Path: logPath}).String() + "\n"
	}
	if res == nil {
		if runErr != nil {
			lastLog = logPath // main prints it with the error
		} else {
			fmt.Fprint(w, logLine)
		}
		return runErr
	}
	box := *res
	if box.Err == "" && runErr != nil {
		box.Err = runErr.Error()
	}
	flags := ""
	if aws {
		flags = " --aws"
	}
	text := pipeline.ResultBox(&box, pipeline.BoxOptions{Elapsed: elapsed, Log: logPath, Flags: flags, Style: term.Style{On: term.ColorEnabled(w)}})
	fmt.Fprint(w, "\n"+text)
	if logPath != "" && !strings.Contains(text, (&url.URL{Scheme: "file", Path: logPath}).String()) {
		fmt.Fprint(w, logLine) // the box links the log only on failure
	}
	if runErr != nil {
		return shownError{runErr}
	}
	return nil
}
