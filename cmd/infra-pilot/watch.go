package main

import (
	"context"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"time"

	"github.com/spf13/cobra"

	"infra-pilot/internal/alerts"
	"infra-pilot/internal/trace"
)

// watchFlags are the flags of alert-triggered triage (`watch <app>`).
type watchFlags struct {
	interval, timeout time.Duration
	firing            bool
}

// Test seams: the triage started for an alarm (the full `triage` flow with its approval gate)
// and the AWS CLI runner of the alarm source (nil = execx.Run).
var (
	triageForAlarm               = runTriage
	alarmRunner    alerts.Runner = nil
)

func watchCmd(o *opts) *cobra.Command {
	var f watchFlags
	cmd := &cobra.Command{
		Use:   "watch [app]",
		Args:  cobra.MaximumNArgs(1),
		Short: "Watch an app's CloudWatch alarms and start triage when one fires; without an app, apply approved infra-pilot PRs",
		Long: `watch <app> polls the deployment's CloudWatch alarms (read-only: describe-alarms and
list-tags-for-resource) every --interval. When an alarm enters ALARM it prints the alarm and
starts the same flow as ` + "`infra-pilot triage <app>`" + `: evidence, read-only investigation, AI root
cause, ONE runbook, the same approval (type yes; delegated approval or the dev auto-approval of
safe runbooks work as for triage), re-verify. Alarms that fire in the same poll share one triage.
An alarm triggers once per entry into ALARM; staying in ALARM or recovering never triggers.

Alarms come from the cloudwatch-alarms module: names start with "<app>-" and carry the tags
app=<app> and service=<service>. Each alarm is recorded in the trace of
.infra-pilot/runs/<app>/watch-<timestamp>/ (infra-pilot trace <app> --run watch-…); the last
state of every alarm is kept in .infra-pilot/runs/<app>/alarm-state.json, so --once from cron
sees the transitions between two runs. Alarms already in ALARM when watching starts are the
baseline; --firing triages them at once (CI: watch <app> --once --firing).

watch without an app applies infra-pilot pull requests as soon as they are approved
(approval.mode: pr; --once checks once).`,
		RunE: func(cmd *cobra.Command, args []string) error {
			if len(args) == 0 && o.app == "" {
				if o.env != "" {
					return errors.New("watch --env needs an app: infra-pilot watch <app> --env " + o.env)
				}
				return runWatchPRs(cmd, o)
			}
			o.useArg(args)
			return runWatchAlarms(cmd, o, f)
		},
	}
	appFlags(cmd, o, false)
	cmd.Flags().BoolVar(&o.once, "once", false, "check once and exit (for cron or CI)")
	cmd.Flags().DurationVar(&f.interval, "interval", time.Minute, "alarm watch: time between two checks of the alarms")
	cmd.Flags().DurationVar(&f.timeout, "timeout", 0, "alarm watch: stop watching after this long (0 = until Ctrl+C)")
	cmd.Flags().BoolVar(&f.firing, "firing", false, "alarm watch: also triage alarms that are already in ALARM when watching starts")
	return cmd
}

// runWatchAlarms is `watch <app>`: poll the alarms, triage when one enters ALARM.
func runWatchAlarms(cmd *cobra.Command, o *opts, f watchFlags) error {
	if f.interval < time.Second {
		return fmt.Errorf("--interval must be at least 1s (got %s)", f.interval)
	}
	p, c, err := o.pipeline(cmd)
	if err != nil {
		return err
	}
	s, err := o.loadSpec(p)
	if err != nil {
		return err
	}
	if s.Target.Cloud != "aws" {
		return fmt.Errorf("alarm watch reads CloudWatch alarms: %s is a %s deployment (use infra-pilot triage %s)", p.App, s.Target.Cloud, p.App)
	}
	region := s.Target.Region
	if region == "" {
		region = c.Targets.AWS.Region
	}
	ui := cmd.OutOrStdout()
	var dir, id string // the watch's trace directory, created at the first alarm
	w := &alerts.Watcher{
		Source:    &alerts.CloudWatch{App: p.App, Region: region, Env: p.ExecEnv(), Exec: alarmRunner},
		UI:        ui,
		Interval:  f.interval,
		Timeout:   f.timeout,
		Once:      o.once,
		Firing:    f.firing,
		StatePath: filepath.Join(p.RunsDir(), "alarm-state.json"),
		Triage: func(ctx context.Context, fired []alerts.Alarm) error {
			if dir == "" {
				id = "watch-" + time.Now().UTC().Format("20060102T150405Z")
				dir = filepath.Join(p.RunsDir(), id)
				if err := os.MkdirAll(dir, 0o755); err != nil {
					return err
				}
			}
			tr := trace.From(ctx)
			tr.Open(dir, id, "watch") // a previous triage's trace is closed; this one continues
			for _, a := range fired {
				tr.Alert(a.Name, a.State, a.Service, a.Reason)
			}
			fmt.Fprintf(ui, "\n  → starting triage of %s (%d alarm(s); trace %s)\n", p.App, len(fired), id)
			return triageForAlarm(cmd, o)
		},
	}
	what := fmt.Sprintf("every %s", f.interval)
	if o.once {
		what = "once"
	}
	fmt.Fprintf(ui, "\n  Watching the CloudWatch alarms of %s (%s · %s, %s)\n", p.App, s.Environment, region, what)
	return w.Run(cmd.Context())
}
