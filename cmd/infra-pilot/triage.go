package main

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"sync"
	"text/tabwriter"
	"time"

	"github.com/spf13/cobra"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/pipeline"
	"infra-pilot/internal/runbook"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/trace"
	"infra-pilot/internal/triage"
)

func triageCmd(o *opts) *cobra.Command {
	cmd := &cobra.Command{
		Use:   "triage <app>",
		Args:  cobra.MaximumNArgs(1),
		Short: "Triage an unhealthy deployment: evidence, AI root cause, ONE approved runbook, re-verify",
		Long: `triage re-runs the deployment's health and route checks, collects evidence (service events,
stopped-task reasons, recent logs and metrics, the last deploy), asks the AI for the root cause
and one runbook from runbooks/ with its parameters, rejects anything outside the runbook policy,
asks for your approval (type yes; delegated approval works as for deploys), runs the runbook's
built-in actions and re-runs the same checks. Everything is recorded in
.infra-pilot/runs/<app>/triage-<timestamp>/.`,
		RunE: func(cmd *cobra.Command, args []string) error {
			o.useArg(args)
			return runTriage(cmd, o)
		},
	}
	appFlags(cmd, o, false)
	return cmd
}

// runTriage is the whole triage flow (shared by `triage` and `ui`).
func runTriage(cmd *cobra.Command, o *opts) error {
	p, c, err := o.pipeline(cmd)
	if err != nil {
		return err
	}
	s, err := o.loadSpec(p)
	if err != nil {
		return err
	}
	cat, err := runbook.Load(c.RunbooksDir())
	if err != nil {
		return fmt.Errorf("runbook catalogue: %w", err)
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
		Exec:  &runbook.Exec{Env: live.Env, Region: live.Region, Cluster: live.Cluster, Kubeconfig: live.Kubeconfig, App: p.App},
		Check: live.Check, LastDeploy: p.LastDeploy(time.Now()),
		Approve: func(ctx context.Context, req triage.Request) (*approval.Record, error) {
			summary := req.Summary
			if p.ApproveFunc != nil { // the approval screen replaces the log, where the root cause was shown
				summary = "\n  Root cause  " + req.RootCause + summary
			}
			return p.ApproveAction(ctx, s, req.Base, summary, approval.VerbRunbook, os.Stdin)
		},
		AutoApproveSafeInDev: c.Runbooks.AutoApproveSafeInDev,
		InvestigateSteps:     c.Runbooks.Steps(),
		RunsDir:              p.RunsDir(), UI: ui, Record: p.Record,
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
	res, err := t.Run(cmd.Context())
	if res != nil {
		emitTriageResult(p, res, err)
		switch {
		case err == nil && res.Outcome == "healthy: nothing to triage":
			fmt.Fprintf(ui, "\n  ✔ %s is healthy: nothing to triage\n", p.App)
		case err == nil:
			fmt.Fprintf(ui, "\n  ✔ %s %s\n", p.App, res.Outcome)
		}
		fmt.Fprintf(ui, "  Record: %s\n", res.Dir)
	}
	return err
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

func runbooksCmd(o *opts) *cobra.Command {
	return &cobra.Command{
		Use:   "runbooks",
		Args:  cobra.NoArgs,
		Short: "List the approved runbook catalogue (runbooks/*.yaml): id, runtimes, risk, parameters",
		RunE: func(cmd *cobra.Command, _ []string) error {
			c, err := o.load()
			if err != nil {
				return err
			}
			cat, err := runbook.Load(c.RunbooksDir())
			if err != nil {
				return err
			}
			w := tabwriter.NewWriter(cmd.OutOrStdout(), 0, 0, 2, ' ', 0)
			fmt.Fprintln(w, "ID\tRUNTIMES\tRISK\tENVIRONMENTS\tPARAMS")
			for _, r := range cat.Runbooks {
				var ps []string
				for _, p := range r.Params {
					if p.Type != runbook.TypeService {
						ps = append(ps, fmt.Sprintf("%s (%s)", p.Name, p.Limits()))
					} else {
						ps = append(ps, p.Name)
					}
				}
				fmt.Fprintf(w, "%s\t%s\t%s\t%s\t%s\n", r.ID, strings.Join(r.Runtimes, ","), r.Risk, strings.Join(r.Environments, ","), strings.Join(ps, ", "))
			}
			if err := w.Flush(); err != nil {
				return err
			}
			auto := "off"
			if c.Runbooks.AutoApproveSafeInDev {
				auto = "on (risk: safe runbooks in dev run without asking)"
			}
			fmt.Fprintf(cmd.OutOrStdout(), "\n%d runbook(s) in %s · auto-approval of safe runbooks in dev: %s\n", len(cat.Runbooks), c.RunbooksDir(), auto)
			return nil
		},
	}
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

// faultService picks the service to break and enforces the demo-only rules (dev, matching runtime).
func faultService(s *spec.Spec, sc *runbook.Scenario, service string) (string, error) {
	if s.Environment != "dev" {
		return "", fmt.Errorf("fault injection is a demo tool and only runs in the dev environment (%s is %q)", s.App, s.Environment)
	}
	if strings.HasPrefix(sc.Name, "ecs-") && s.Target.Cloud != "aws" {
		return "", fmt.Errorf("scenario %s needs an AWS deployment", sc.Name)
	}
	var candidates []string
	for _, sv := range s.Services {
		if s.EffectiveRuntime(sv) == sc.Runtime {
			candidates = append(candidates, sv.Name)
		}
	}
	switch {
	case service != "" && !slices.Contains(candidates, service):
		return "", fmt.Errorf("service %q is not a %s service of %s (candidates: %s)", service, sc.Runtime, s.App, strings.Join(candidates, ", "))
	case service != "":
		return service, nil
	case len(candidates) == 1:
		return candidates[0], nil
	case len(candidates) == 0:
		return "", fmt.Errorf("%s has no %s service for scenario %s", s.App, sc.Runtime, sc.Name)
	}
	return "", fmt.Errorf("%s has several %s services: choose one with --service (%s)", s.App, sc.Runtime, strings.Join(candidates, ", "))
}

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
	svc, err := faultService(s, sc, service)
	if err != nil {
		return err
	}
	ui := cmd.OutOrStdout()
	fmt.Fprintf(ui, "\n  DEMO FAULT %s on %s/%s (dev)\n", sc.Name, p.App, svc)
	live, err := p.Live(cmd.Context(), s)
	if err != nil {
		return err
	}
	defer live.Close()
	id := "fault-" + time.Now().UTC().Format("20060102T150405Z")
	dir := filepath.Join(p.RunsDir(), id)
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return err
	}
	trace.From(cmd.Context()).Open(dir, id, "fault")
	alog, err := os.Create(filepath.Join(dir, "actions.log"))
	if err != nil {
		return err
	}
	defer alog.Close()
	ex := &runbook.Exec{Env: live.Env, Region: live.Region, Cluster: live.Cluster, Kubeconfig: live.Kubeconfig, App: p.App, Log: alog}
	steps, err := runbook.PrepareFault(cmd.Context(), ex, sc, svc)
	if err != nil {
		return fmt.Errorf("fault %s cannot run: %w", sc.Name, err)
	}
	h := sha256.Sum256([]byte(sc.Name + "\n" + svc + "\n" + steps[0].Description))
	fp := hex.EncodeToString(h[:])
	base := approval.Record{RunID: id, App: p.App, Environment: s.Environment, Fingerprint: fp, Recommendation: "demo fault " + sc.Name}
	summary := fmt.Sprintf("\n  Will do     %s\n  Heal with   infra-pilot triage %s  (expected runbook: %s)\n", steps[0].Description, p.App, sc.Heals)
	rec, err := p.ApproveAction(cmd.Context(), s, base, summary, approval.VerbFault, os.Stdin)
	if err == nil {
		err = approval.Verify(rec, fp)
	}
	if err != nil {
		return fmt.Errorf("fault not injected: %w", err)
	}
	_ = approval.Save(filepath.Join(dir, "approval.json"), rec)
	trace.From(cmd.Context()).Approval(rec.Method, rec.Approver, "approved", rec.Reference)
	res, err := runbook.Execute(cmd.Context(), ex, steps)
	b, _ := json.MarshalIndent(map[string]any{"scenario": sc.Name, "service": svc, "approval": rec, "steps": res}, "", "  ")
	_ = os.WriteFile(filepath.Join(dir, "result.json"), b, 0o644)
	if err != nil {
		return err
	}
	if len(res) == 0 || res[0].Status == "unchanged" {
		return errors.New("nothing changed: the service is already in the fault state")
	}
	fmt.Fprintf(ui, "\n  ⚡ %s: %s\n  Next: infra-pilot triage %s\n  Record: %s\n", sc.Name, res[0].Detail, p.App, dir)
	return nil
}
