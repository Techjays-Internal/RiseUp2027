package main

import (
	"context"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"github.com/spf13/cobra"

	"infra-pilot/internal/alerts"
	"infra-pilot/internal/approval"
	"infra-pilot/internal/operator"
	"infra-pilot/internal/pipeline"
	"infra-pilot/internal/runbook"
	"infra-pilot/internal/trace"
	"infra-pilot/internal/triage"
)

func triageCmd(o *opts) *cobra.Command {
	var alarm string
	cmd := &cobra.Command{
		Use:   "triage <app>",
		Args:  cobra.MaximumNArgs(1),
		Short: "Triage an unhealthy deployment: evidence, AI root cause, ONE approved runbook, re-verify",
		Long: `triage re-runs the deployment's health and route checks, collects evidence (service events,
stopped-task reasons, recent logs and metrics, the last deploy), asks the AI for the root cause
and one runbook from runbooks/ with its parameters, rejects anything outside the runbook policy,
asks for your approval (type yes; delegated approval works as for deploys), runs the runbook's
built-in actions and re-runs the same checks. Everything is recorded in
.infra-pilot/runs/<app>/triage-<timestamp>/.

--alarm <name> reads that CloudWatch alarm of the app (read-only) and triages it as watch does:
the alarm's metric, threshold, dimensions and state reason become evidence, changes are timed
relative to it, and a firing alarm is triaged even when every health check passes (a p95
latency alarm). When no runbook fits or the AI's confidence is low, triage escalates: it writes
handoff.md for the engineer and changes nothing.`,
		RunE: func(cmd *cobra.Command, args []string) error {
			o.useArg(args)
			if alarm == "" {
				return runTriage(cmd, o, nil)
			}
			return runTriageAlarm(cmd, o, alarm)
		},
	}
	appFlags(cmd, o, false)
	cmd.Flags().StringVar(&alarm, "alarm", "", "triage this CloudWatch alarm of the app (read with describe-alarms; AWS only)")
	return cmd
}

// runTriageAlarm reads one alarm of the app and triages it.
func runTriageAlarm(cmd *cobra.Command, o *opts, name string) error {
	p, c, err := o.pipeline(cmd)
	if err != nil {
		return err
	}
	s, err := o.loadSpec(p)
	if err != nil {
		return err
	}
	if s.Target.Cloud != "aws" {
		return fmt.Errorf("--alarm reads CloudWatch alarms: %s is a %s deployment", p.App, s.Target.Cloud)
	}
	src := alarmSource(p.App, regionOf(s.Target.Region, c.Targets.AWS.Region), p.ExecEnv())
	alarms, err := src.Alarms(cmd.Context())
	if err != nil {
		return err
	}
	for _, a := range alarms {
		if a.Name == name {
			trace.From(cmd.Context()).Alert(a.Name, a.State, a.Service, a.Reason)
			return runTriage(cmd, o, []alerts.Alarm{a})
		}
	}
	var names []string
	for _, a := range alarms {
		names = append(names, a.Name)
	}
	return fmt.Errorf("alarm %q is not an alarm of %s (alarms: %s)", name, p.App, strings.Join(names, ", "))
}

// alarmSource is the read-only CloudWatch alarm source of an app.
func alarmSource(app, region string, env []string) *alerts.CloudWatch {
	return &alerts.CloudWatch{App: app, Region: region, Env: env, Exec: alarmRunner}
}

func regionOf(spec, cfg string) string {
	if spec != "" {
		return spec
	}
	return cfg
}

// toAlerts converts watched alarms into triage context.
func toAlerts(as []alerts.Alarm) []triage.Alert {
	var out []triage.Alert
	for _, a := range as {
		x := triage.Alert{Name: a.Name, State: a.State, Service: a.Service, Metric: a.Metric, Namespace: a.Namespace, Statistic: a.Statistic, Expression: a.Expression,
			Threshold: a.Threshold, Comparison: a.Comparison, Period: a.Period, EvaluationPeriods: a.EvaluationPeriods,
			Reason: a.Reason, Description: a.Description, Since: a.Since}
		for _, d := range a.Dimensions {
			x.Dimensions = append(x.Dimensions, triage.Dimension{Name: d.Name, Value: d.Value})
		}
		out = append(out, x)
	}
	return out
}

// deployRecord is the triage view of the last deploy's run record.
func deployRecord(r *pipeline.Run) *triage.Deploy {
	if r == nil || r.Approval == nil {
		return nil
	}
	d := &triage.Deploy{RunID: r.ID, At: r.Approval.ApprovedAt, Outcome: r.Outcome, Approver: r.Approval.Approver}
	if r.PR != nil {
		d.GitSHA = r.PR.HeadSHA
	}
	for _, im := range r.Images {
		d.Images = append(d.Images, triage.DeployImage{Service: im.Service, Ref: im.Ref, Digest: im.Digest})
	}
	return d
}

// runTriage is the whole triage flow (shared by `triage`, `watch` and `ui`); alarms are the
// alarms that started it (nil for a manual triage).
func runTriage(cmd *cobra.Command, o *opts, alarms []alerts.Alarm) error {
	p, c, err := o.pipeline(cmd)
	if err != nil {
		return err
	}
	s, err := o.loadSpec(p)
	if err != nil {
		return err
	}
	cat, guard, err := loadGuarded(c)
	if err != nil {
		return err
	}
	prov, err := p.Provider()
	if err != nil {
		return err
	}
	ui := cmd.OutOrStdout()
	fmt.Fprintf(ui, "\n  Triage %s (%s · %s/%s)\n\n", p.App, s.Environment, s.Target.Cloud, s.Target.Runtime)
	p.Emit(pipeline.Event{Kind: pipeline.EventRunStarted, RunKind: "triage"})
	live, err := p.Live(cmd.Context(), s)
	if err != nil {
		return err
	}
	defer live.Close()

	var mu sync.Mutex
	started := map[string]time.Time{}
	t := &triage.Triage{
		App: p.App, Spec: s, Catalogue: cat, LLM: prov,
		Exec: &runbook.Exec{Env: live.Env, ExecuteEnv: c.RunbookExecuteEnv(live.Env), Region: live.Region, Cluster: live.Cluster, Kubeconfig: live.Kubeconfig, App: p.App,
			RolledBackFrom: runbook.RolledBackFrom(p.RunsDir())},
		Check: live.Check, LastDeploy: p.LastDeploy(time.Now()),
		Approve: func(ctx context.Context, req triage.Request) (*approval.Record, error) {
			summary := req.Summary
			if p.ApproveFunc != nil { // the approval screen replaces the log, where the root cause was shown
				summary = "\n  Root cause  " + req.RootCause + summary
			}
			// The decision is printed by triage after the tier and hard-stop checks.
			return p.ApproveActionDeferred(ctx, s, req.Base, summary, approval.VerbRunbook, os.Stdin)
		},
		Alerts: toAlerts(alarms), Deploy: deployRecord(p.LastDeployRun()),
		AutoApproveSafeInDev: c.Runbooks.AutoApproveSafeInDev,
		Grants:               c.Approval.Delegations, Policy: &c.ApprovalPolicy, Guard: guard,
		InvestigateSteps: c.Runbooks.Steps(),
		RunsDir:          p.RunsDir(), UI: ui, Record: p.Record,
		Stage: func(name, status, detail string, begin bool) {
			mu.Lock()
			defer mu.Unlock()
			if begin {
				started[name] = time.Now()
				p.Emit(pipeline.Event{Kind: pipeline.EventStageBegin, Stage: pipeline.Stage{Name: name}})
				return
			}
			p.Emit(pipeline.Event{Kind: pipeline.EventStageEnd, Stage: pipeline.Stage{Name: name, Status: status, Detail: detail, Duration: time.Since(started[name])}})
		},
	}
	t.Operator = operatorPreflight(cmd.Context(), ui, live.OperatorCIDRs, live.OperatorSource)
	if len(alarms) > 0 && s.Target.Cloud == "aws" {
		src := alarmSource(p.App, live.Region, p.ExecEnv())
		t.AlarmState = func(ctx context.Context) (map[string]string, error) {
			as, err := src.Alarms(ctx)
			states := map[string]string{}
			for _, a := range as {
				states[a.Name] = a.State
			}
			return states, err
		}
	}
	res, err := t.Run(cmd.Context())
	if res != nil {
		emitTriageResult(p, res, err)
		switch {
		case err == nil && res.Outcome == "healthy: nothing to triage":
			fmt.Fprintf(ui, "\n  ✔ %s is healthy: nothing to triage\n", p.App)
		case err == nil:
			fmt.Fprintf(ui, "\n  ✔ %s %s\n", p.App, res.Outcome)
		case res.Escalation != nil:
			fmt.Fprintf(ui, "\n  ⚑ %s escalated to an engineer: %s\n  Handoff: %s\n", p.App, res.Escalation.Reason, res.Escalation.File)
		}
		fmt.Fprintf(ui, "  Record: %s\n", res.Dir)
	}
	return err
}

// egressIP is the test seam of the operator preflight (this machine's public IP).
var egressIP = operator.EgressIP

// operatorPreflight checks that this machine's public IP is in the stack's operator_cidrs and
// says so clearly when it is not: checks through the load balancer will then time out for a
// reason that is not a service fault (12 Dec 2026 live drills, finding F3).
func operatorPreflight(ctx context.Context, ui io.Writer, cidrs []string, source string) *operator.Access {
	a := operator.Check(ctx, cidrs, source, egressIP)
	switch {
	case a.Blocked():
		fmt.Fprintf(ui, "  ! operator preflight: %s\n\n", a.Message())
	case a.Known:
		fmt.Fprintf(ui, "  ✓ operator preflight: this machine's public IP is in operator_cidrs (%s)\n", a.Source)
	case len(cidrs) > 0:
		fmt.Fprintf(ui, "  • operator preflight skipped: %s\n", a.Note)
	}
	return &a
}

// emitTriageResult shows the outcome on the result screen of `infra-pilot ui` (checks after the
// runbook when it ran; the evidence is offered as the diagnosis file).
func emitTriageResult(p *pipeline.P, res *triage.Result, err error) {
	r := &pipeline.Result{RunID: res.ID, RunKind: "triage", Outcome: res.Outcome, Health: res.After, RunDir: res.Dir,
		Diagnosis: filepath.Join(res.Dir, "evidence.md")}
	if len(r.Health) == 0 {
		r.Health = res.Before
	}
	if err != nil {
		r.Err = err.Error()
	}
	p.Emit(pipeline.Event{Kind: pipeline.EventResult, RunID: res.ID, RunKind: "triage", Result: r})
}

func faultCmd(o *opts) *cobra.Command {
	var scenario, service string
	cmd := &cobra.Command{
		Use:   "fault <app> --scenario <name>",
		Args:  cobra.MaximumNArgs(1),
		Short: "DEMO TOOL: inject a known fault into a dev deployment (needs the same approval as a deploy)",
		Long: `fault breaks a dev deployment in a known way, to demonstrate triage:
  deploy -> fault -> triage -> approve -> healed.
It refuses every environment except dev and asks for approval like a deploy (type yes, or an
explicit delegation). Scenarios:
` + scenarioHelp(),
		RunE: func(cmd *cobra.Command, args []string) error {
			o.useArg(args)
			return runFault(cmd, o, scenario, service)
		},
	}
	appFlags(cmd, o, false)
	cmd.Flags().StringVar(&scenario, "scenario", "", "fault to inject: "+strings.Join(runbook.ScenarioNames(), ", "))
	cmd.Flags().StringVar(&service, "service", "", "service to break (default: the only service on the scenario's runtime)")
	_ = cmd.MarkFlagRequired("scenario")
	return cmd
}

func scenarioHelp() string {
	var b strings.Builder
	for _, s := range runbook.Scenarios {
		fmt.Fprintf(&b, "  %-15s %s (heal: %s)\n", s.Name, s.Description, s.Heals)
	}
	return b.String()
}

// runFault is the cobra wrapper of triage.InjectFault: it resolves the scenario, the pipeline and
// the spec, and supplies the live deployment and the deploy-style approval.
func runFault(cmd *cobra.Command, o *opts, scenario, service string) error {
	sc := runbook.GetScenario(scenario)
	if sc == nil {
		return fmt.Errorf("unknown scenario %q (use one of %s)", scenario, strings.Join(runbook.ScenarioNames(), ", "))
	}
	p, _, err := o.pipeline(cmd)
	if err != nil {
		return err
	}
	s, err := o.loadSpec(p)
	if err != nil {
		return err
	}
	return triage.InjectFault(cmd.Context(), triage.Fault{
		App: p.App, Spec: s, Scenario: sc, Service: service, RunsDir: p.RunsDir(), UI: cmd.OutOrStdout(),
		Live: func(ctx context.Context) (runbook.Exec, func(), error) {
			live, err := p.Live(ctx, s)
			if err != nil {
				return runbook.Exec{}, nil, err
			}
			return runbook.Exec{Env: live.Env, ExecuteEnv: p.Cfg.RunbookExecuteEnv(live.Env), Region: live.Region, Cluster: live.Cluster, Kubeconfig: live.Kubeconfig, App: p.App}, live.Close, nil
		},
		Approve: func(ctx context.Context, base approval.Record, summary string) (*approval.Record, error) {
			return p.ApproveAction(ctx, s, base, summary, approval.VerbFault, os.Stdin)
		},
	})
}
