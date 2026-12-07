package pipeline

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"reflect"
	"slices"
	"strings"
	"time"

	"gopkg.in/yaml.v3"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/gates"
	"infra-pilot/internal/generate"
	"infra-pilot/internal/health"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/memory"
	"infra-pilot/internal/remediate"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/target"
	"infra-pilot/internal/tf"
)

// installHooks returns the guard/validate install and restore functions for main.tf.
func (p *P) installHooks(s *spec.Spec) (func() (string, error), func(context.Context, string) ([]string, error), func(context.Context, string) error) {
	current := func() (string, error) { return generate.ReadPlaceholder(p.TFDir(), p.Cfg.Root) }
	install := func(ctx context.Context, tf string) ([]string, error) {
		args, err := p.initArgs(s)
		if err != nil {
			return nil, err
		}
		return generate.Install(ctx, p.Cfg, s, p.TFDir(), p.tf(io.Discard), args, tf)
	}
	restore := func(ctx context.Context, tf string) error {
		_, err := install(ctx, tf)
		return err
	}
	return current, install, restore
}

// RemediateGates lets the agent revise main.tf while the gates block, within the attempt limit.
// Every revision is guarded, validated, re-planned, re-gated and re-reviewed. Nothing is applied.
func (p *P) RemediateGates(ctx context.Context, s *spec.Spec, r *Run) error {
	prov, err := p.provider()
	if err != nil {
		return err
	}
	cat, err := target.DescribeModules(p.Cfg.Root, s.Target.Cloud)
	if err != nil {
		return err
	}
	specYAML, _ := yaml.Marshal(s)
	current, install, restore := p.installHooks(s)
	max := p.maxRemediations()
	p.step("self-remediation: %d blocking finding(s), up to %d attempt(s) (%s)", len(remediate.Blocking(r.Gates)), max, prov.Name())
	rem := &remediate.Remediator{LLM: prov, Max: max, Hooks: remediate.Hooks{
		Current: current, Install: install, Restore: restore,
		Replan: func(ctx context.Context) (*gates.Report, error) {
			if err := p.Plan(ctx, s, r, false); err != nil {
				return nil, err
			}
			return r.Gates, nil
		},
	}, Log: func(f string, a ...any) { fmt.Fprintf(p.Out, "    "+f+"\n", a...) }}
	r.begin("remediate")
	system := remediate.GateSystem(cat)
	if block := p.lessonsBlock(ctx, "remediate", append(p.runTags(s), memory.FindingTags(findingIDs(remediate.Blocking(r.Gates)))...)); block != "" {
		system += "\n\n" + block
	}
	attempts, final, usage, err := rem.Gates(ctx, system, string(specYAML), r.Gates)
	r.Remediations = append(r.Remediations, attempts...)
	p.recordRemediations(ctx, s, attempts)
	r.LLM = append(r.LLM, usage...)
	if final != nil {
		r.Gates = final
	}
	status := "resolved"
	if r.Gates.Blocked {
		status = "still-blocked"
	}
	r.end("remediate", status, fmt.Sprintf("%d attempt(s)", len(attempts)))
	for _, a := range attempts {
		if a.SpecChanges {
			fmt.Fprintf(p.Out, "    note: attempt %d says a deploy.yaml change is needed; see run.json remediations\n", a.N)
		}
	}
	return err
}

// Diagnose analyses failed health checks of run r and, for a Terraform fix, prepares a NEW plan
// that needs a new human approval. It never applies anything.
func (p *P) Diagnose(ctx context.Context, s *spec.Spec, r *Run, cluster string) error {
	prov, err := p.provider()
	if err != nil {
		return err
	}
	p.step("self-diagnosis of unhealthy services (%s)", prov.Name())
	specYAML, _ := yaml.Marshal(s)
	current, install, restore := p.installHooks(s)
	d := &remediate.Diagnoser{LLM: prov, Hooks: remediate.DiagnoseHooks{
		Current: current, Install: install, Restore: restore,
		Collect: func(ctx context.Context, svc string) (string, error) { return p.collectEvidence(ctx, cluster, svc) },
		NewPlan: func(ctx context.Context) (string, error) { return p.newPlanFrom(ctx, s, r) },
		Context: func() string { return p.generatedDockerfiles(s) },
	}}
	diag, resp, err := d.Run(ctx, string(specYAML), r.Health)
	if resp != nil {
		r.LLM = append(r.LLM, resp)
	}
	if diag != nil {
		r.Diagnosis = diag
		p.mem().runID = r.ID
		p.record(ctx, memory.Event{Kind: memory.KindDiagnosis, Tags: p.runTags(s), Summary: "health checks failed: " + diag.RootCause,
			Data: map[string]string{"fix_type": diag.FixType, "fix_status": diag.FixStatus, "notes": strings.Join(diag.Notes, " ")}})
		_ = os.WriteFile(filepath.Join(p.RunDir(r.ID), "diagnosis.md"), []byte(diag.Markdown(p.App, r.Health)), 0o600)
		fmt.Fprintf(p.Out, "    root cause: %s\n    fix: %s (%s)\n", diag.RootCause, diag.FixType, diag.FixStatus)
		if diag.NewRunID != "" {
			fmt.Fprintf(p.Out, "    corrected plan prepared (run %s); it needs your approval: infra-pilot apply --app %s\n", diag.NewRunID, p.App)
		}
	}
	return err
}

// newPlanFrom creates a new run that reuses the images of run r and plans the current main.tf.
func (p *P) newPlanFrom(ctx context.Context, s *spec.Spec, r *Run) (string, error) {
	nr, err := p.newRun(s.Environment, "deploy")
	if err != nil {
		return "", err
	}
	if nr.ID <= r.ID { // same second: keep IDs strictly increasing
		time.Sleep(time.Second)
		if nr, err = p.newRun(s.Environment, "deploy"); err != nil {
			return "", err
		}
	}
	if b, err := os.ReadFile(filepath.Join(p.RunDir(r.ID), "images.tfvars.json")); err == nil {
		_ = os.WriteFile(filepath.Join(p.RunDir(nr.ID), "images.tfvars.json"), b, 0o600) // #nosec G703 -- run directory of the run just created (timestamp ID)
	}
	nr.Images = r.Images
	nr.Bundle = r.Bundle // compose-host: the same source bundle (its file stays in run r until uploaded)
	if err := p.Plan(ctx, s, nr, false); err != nil {
		nr.Outcome = "plan failed: " + firstLine(err.Error())
		_ = p.save(nr)
		return nr.ID, err
	}
	nr.Outcome = "awaiting approval"
	if nr.Gates != nil && nr.Gates.Blocked {
		nr.Outcome = "blocked"
	}
	return nr.ID, p.save(nr)
}

// collectEvidence returns recent ECS service events and container logs for a service (unredacted;
// the diagnoser redacts before anything reaches the AI).
func (p *P) collectEvidence(ctx context.Context, cluster, svc string) (string, error) {
	region := p.Cfg.Targets.AWS.Region
	var b strings.Builder
	ev, err := execx.Run(ctx, execx.Cmd{Name: "aws", Env: p.awsEnv(), Timeout: time.Minute, Args: []string{
		"ecs", "describe-services", "--cluster", cluster, "--services", svc, "--region", region,
		"--query", "services[0].events[0:10].[createdAt,message]", "--output", "text"}})
	if err == nil {
		b.WriteString("ECS service events (newest first):\n" + strings.TrimSpace(ev.Stdout) + "\n")
	} else {
		b.WriteString("ECS service events unavailable: " + firstLine(err.Error()) + "\n")
	}
	logs, err := execx.Run(ctx, execx.Cmd{Name: "aws", Env: p.awsEnv(), Timeout: time.Minute, Args: []string{
		"logs", "tail", "/ecs/" + cluster + "/" + svc, "--since", "30m", "--format", "short", "--region", region}})
	if err == nil {
		b.WriteString("Container logs (last 50 lines):\n" + execx.Tail(logs.Stdout, 50) + "\n")
	} else {
		b.WriteString("Container logs unavailable: " + firstLine(err.Error()) + "\n")
	}
	return b.String(), nil
}

// DiagnoseLatest re-checks the health of the latest applied run and diagnoses failures.
func (p *P) DiagnoseLatest(ctx context.Context, s *spec.Spec) error {
	r, err := p.LoadRun("")
	if err != nil {
		return err
	}
	if r.Approval == nil {
		// latest may be an unapproved follow-up plan: find the newest applied run
		entries, _ := os.ReadDir(p.RunsDir())
		for i := len(entries) - 1; i >= 0 && (r == nil || r.Approval == nil); i-- {
			if entries[i].IsDir() {
				r, _ = p.LoadRun(entries[i].Name())
			}
		}
		if r == nil || r.Approval == nil {
			return fmt.Errorf("no applied run found for %s", p.App)
		}
	}
	outs, err := p.tf(nil).Output(ctx)
	if err != nil {
		return err
	}
	p.step("health check of run %s", r.ID)
	hc := p.healthChecker(s, outs, time.Minute)
	r.Health = hc.Run(ctx, s)
	unhealthy := 0
	for _, c := range r.Health {
		if !c.OK {
			unhealthy++
		}
		fmt.Fprintf(p.Out, "    %-5v %-28s running %-5s %s\n", c.OK, c.Service, c.Running, c.Detail)
	}
	if unhealthy == 0 {
		fmt.Fprintln(p.Out, "    all services healthy; nothing to diagnose")
		return p.save(r)
	}
	err = p.Diagnose(ctx, s, r, hc.Cluster)
	if serr := p.save(r); serr != nil && err == nil {
		err = serr
	}
	return err
}

// AutoFix drives the self-healing loop: after an approved deploy fails its end-to-end checks,
// infra-pilot applies the diagnosed fix, re-plans, and applies it WITHOUT asking only when the
// change is limited to application wiring and passes every control. Anything else asks.
type AutoFix struct {
	Round int              // 1-based fix round (0 = not in the loop)
	Max   int              // rounds allowed (approval.auto_fix_rounds)
	Base  *approval.Record // approval of the deploy that started the loop (human or delegated)
}

// wiringTypes may be deleted or replaced by an automatic fix: they hold no data.
var wiringTypes = map[string]bool{
	"aws_ecs_task_definition": true, "aws_ecs_service": true, "aws_iam_role_policy": true, "aws_iam_role": true,
	"aws_service_discovery_service": true, "aws_lb_target_group": true, "aws_lb_listener": true, "aws_lb_listener_rule": true,
	"aws_vpc_security_group_ingress_rule": true, "aws_vpc_security_group_egress_rule": true,
	"aws_secretsmanager_secret_version": true, "aws_cloudwatch_log_group": true, "terraform_data": true,
	"kubectl_manifest": true, "google_cloud_run_v2_service": true,
}

// unsafeFix explains why a fix plan needs a human (empty when it may be applied automatically).
func (p *P) unsafeFix(r *Run) string {
	b, err := os.ReadFile(filepath.Join(p.RunDir(r.ID), "plan.json"))
	if err != nil {
		return "plan not readable"
	}
	sum, err := tf.Summarise(b)
	if err != nil {
		return err.Error()
	}
	var bad []string
	for _, c := range sum.Changes {
		for _, a := range c.Actions {
			if a == "delete" && !wiringTypes[c.Type] {
				bad = append(bad, c.Address)
			}
		}
	}
	if len(bad) > 0 {
		return "it deletes or replaces non-wiring resources: " + strings.Join(bad, ", ")
	}
	return ""
}

// autoApprove returns the approval for an automatic fix round, or nil with the reason a human is needed.
func (p *P) autoApprove(r *Run, base approval.Record, blocked bool) (*approval.Record, string) {
	if p.Fix == nil || p.Fix.Round == 0 || p.Fix.Base == nil {
		return nil, ""
	}
	if blocked {
		return nil, "the checks block the fix plan"
	}
	if why := p.unsafeFix(r); why != "" {
		return nil, why
	}
	rec := base
	rec.Approver = "infra-pilot (auto-fix)"
	rec.Method = "auto-fix"
	rec.ApprovedAt = time.Now().UTC()
	rec.Reference = fmt.Sprintf("fix round %d/%d of the deploy approved by %s (%s); wiring-only change, all checks passed",
		p.Fix.Round, p.Fix.Max, p.Fix.Base.Approver, p.Fix.Base.Method)
	return &rec, ""
}

// ApplyFix writes the diagnosed fix of run r. It reports whether a fix was written; Terraform
// fixes were already installed (and validated) by the diagnosis.
func (p *P) ApplyFix(s *spec.Spec, r *Run) (bool, error) {
	d := r.Diagnosis
	if d == nil {
		return false, nil
	}
	switch d.FixType {
	case "terraform":
		return d.FixStatus == "proposed-plan", nil
	case "spec":
		var ns spec.Spec
		if err := yaml.Unmarshal([]byte(d.SpecYAML), &ns); err != nil {
			return false, fmt.Errorf("spec fix is not valid YAML: %w", err)
		}
		if err := ns.Validate(); err != nil {
			return false, fmt.Errorf("spec fix is invalid: %w", err)
		}
		if ns.App != s.App || !reflect.DeepEqual(ns.Target, s.Target) {
			return false, fmt.Errorf("spec fix may not change the app or target")
		}
		p.backupSpec()
		return true, os.WriteFile(p.SpecPath(), []byte(d.SpecYAML), 0o644) // #nosec G306 -- repository source file (Terraform/YAML/docs) meant to be reviewed and committed; holds no secret values (gitleaks gate); validated above
	case "dockerfile":
		for _, sv := range s.Services {
			if sv.Name == d.Service && sv.Build != nil && sv.Build.Generate {
				path := filepath.Join(p.DeployDir(), "build", sv.Name, "Dockerfile")
				if !fileExists(path) || strings.TrimSpace(d.Dockerfil) == "" {
					return false, nil
				}
				return true, os.WriteFile(path, []byte(d.Dockerfil), 0o644) // #nosec G306 -- repository source file (Terraform/YAML/docs) meant to be reviewed and committed; holds no secret values (gitleaks gate); generated Dockerfile kept for review
			}
		}
		return false, fmt.Errorf("dockerfile fix for %q: only Dockerfiles generated by infra-pilot may be changed", d.Service)
	}
	return false, nil
}

// generatedDockerfiles lists the Dockerfiles infra-pilot generated, for the diagnosis prompt.
func (p *P) generatedDockerfiles(s *spec.Spec) string {
	var b strings.Builder
	for _, sv := range s.Services {
		if sv.Build == nil || !sv.Build.Generate {
			continue
		}
		if c, err := os.ReadFile(filepath.Join(p.DeployDir(), "build", sv.Name, "Dockerfile")); err == nil {
			fmt.Fprintf(&b, "\n### Generated Dockerfile: %s\n```dockerfile\n%s\n```\n", sv.Name, c)
		}
	}
	if b.Len() == 0 {
		return ""
	}
	return "## Generated Dockerfiles\n" + b.String()
}

// Additive helpers for `infra-pilot triage` and `infra-pilot fault` (internal/triage,
// internal/runbook). They expose what the pipeline already does (checks, approval, memory)
// without changing the deploy flow.

// Live is what triage, runbooks and demo faults need to reach a deployed application, from the
// root Terraform outputs (`cluster_name`, `kubeconfig`, `endpoints`).
type Live struct {
	Cluster    string
	Region     string
	Env        []string
	Kubeconfig string // a private temp file with the kubeconfig output ("" when there is none)
	// Check runs the same health and route checks as the verify stage of a deploy.
	Check   func(ctx context.Context, wait time.Duration) []health.Check
	cleanup func()
}

// Close removes the kubeconfig file.
func (l *Live) Close() {
	if l.cleanup != nil {
		l.cleanup()
	}
}

// Live reads the root outputs (read-only) and prepares checks and command access.
func (p *P) Live(ctx context.Context, s *spec.Spec) (*Live, error) {
	outs, err := p.tf(nil).Output(ctx)
	if err != nil {
		return nil, fmt.Errorf("reading the deployment's outputs (is %s deployed?): %w", p.App, err)
	}
	hc := p.healthChecker(s, outs, 0)
	l := &Live{Cluster: hc.Cluster, Region: hc.Region, Env: p.ExecEnv(), cleanup: func() {}}
	if hc.Kubeconfig != "" {
		f, err := os.CreateTemp("", "infra-pilot-kubeconfig-*")
		if err != nil {
			return nil, err
		}
		_ = f.Chmod(0o600)
		_, werr := f.WriteString(hc.Kubeconfig)
		if cerr := f.Close(); werr == nil {
			werr = cerr // a short write must not leave a truncated kubeconfig in use
		}
		if werr != nil {
			_ = os.Remove(f.Name())
			return nil, werr
		}
		l.Kubeconfig, l.cleanup = f.Name(), func() { _ = os.Remove(f.Name()) }
	}
	if _, err := p.startForwards(s, outs); err != nil {
		fmt.Fprintf(p.Out, "    %v\n", err) // checks then report the endpoint as unreachable
	}
	l.Check = func(ctx context.Context, wait time.Duration) []health.Check {
		c := p.healthChecker(s, outs, wait)
		checks := c.Run(ctx, s)
		checks = append(checks, health.CheckRoutes(ctx, health.Routes(s, c.Endpoints, p.TFDir()), nil)...)
		return append(checks, p.checkInternalLogs(ctx, s, c.Cluster)...)
	}
	return l, nil
}

// Provider returns the configured AI provider (or the injected one).
func (p *P) Provider() (llm.Provider, error) { return p.provider() }

// Record stores a memory event for this app (best effort).
func (p *P) Record(ctx context.Context, e memory.Event) { p.record(ctx, e) }

// Emulator reports whether the spec's cloud is a local emulator.
func (p *P) Emulator(s *spec.Spec) bool {
	return (s.Target.Cloud == "aws" && p.Cfg.Targets.AWS.Emulator) || (s.Target.Cloud == "gcp" && p.Cfg.Targets.GCP.Emulator)
}

// LastDeploy describes the newest applied deploy run: id, outcome, approver and how long ago.
func (p *P) LastDeploy(now time.Time) string {
	entries, _ := os.ReadDir(p.RunsDir())
	for i := len(entries) - 1; i >= 0; i-- {
		if !entries[i].IsDir() {
			continue
		}
		b, err := os.ReadFile(filepath.Join(p.RunsDir(), entries[i].Name(), "run.json"))
		if err != nil {
			continue // triage-* directories and incomplete runs
		}
		var r Run
		if json.Unmarshal(b, &r) != nil || r.Kind != "deploy" || r.Approval == nil {
			continue
		}
		at := r.Approval.ApprovedAt
		return fmt.Sprintf("run %s: %s; approved by %s (%s) at %s, %s ago", r.ID, r.Outcome, r.Approval.Approver,
			r.Approval.Method, at.Format(time.RFC3339), now.Sub(at).Round(time.Minute))
	}
	return "no applied deploy found in .infra-pilot/runs/" + p.App
}

// ApproveAction asks for approval of an operational action (a triage runbook or a demo fault)
// exactly as Apply does for a plan: an explicit delegation (INFRA_PILOT_DELEGATED_APPROVAL, real
// clouds only with approval.delegated_real_cloud_apps), else the approval screen of
// `infra-pilot ui`, else a typed "yes" in the terminal. Nothing is approved by default.
func (p *P) ApproveAction(ctx context.Context, s *spec.Spec, base approval.Record, summary, verb string, in *os.File) (*approval.Record, error) {
	realAllowed := slices.Contains(p.Cfg.Approval.DelegatedRealCloudApps, p.App)
	rec, delegated, err := approval.Delegated(base, false, p.Emulator(s), realAllowed)
	if delegated {
		if err == nil {
			p.FlushPhases()
			fmt.Fprint(p.ui(), summary)
			p.say("\n  Approved by delegation: %s", rec.Reference)
		}
		return rec, err
	}
	if p.ApproveFunc != nil {
		req := ApprovalRequest{App: p.App, RunID: base.RunID, Environment: s.Environment, Target: s.Target.Cloud + "/" + s.Target.Runtime,
			Verb: verb, Summary: summary}
		return approval.Ask(isTerminal(in), base, false, func() (bool, error) { return p.ApproveFunc(ctx, req) })
	}
	p.FlushPhases()
	return approval.Confirm(in, p.ui(), isTerminal(in), base, false, summary, verb)
}
