package main

import (
	"context"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"time"

	xterm "github.com/charmbracelet/x/term"
	"github.com/spf13/cobra"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/generate"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/pipeline"
	"infra-pilot/internal/report"
	"infra-pilot/internal/scan"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/target"
	"infra-pilot/internal/term"
	"infra-pilot/internal/trace"
	"infra-pilot/internal/tui"
)

func prepare(cmd *cobra.Command, o *opts, destroy bool) (*pipeline.P, *spec.Spec, *pipeline.Run, error) {
	p, c, err := o.pipeline(cmd)
	if err != nil {
		return nil, nil, nil, err
	}
	p.MaxRemediations = o.maxRemediations
	warnExpiredRisks(cmd.ErrOrStderr(), c, time.Now())
	if err := ensureLocal(cmd.Context(), c, cmd.OutOrStdout()); err != nil {
		return nil, nil, nil, err
	}
	sourceFile := filepath.Join(p.DeployDir(), ".source")
	if o.repo == "" {
		if b, rerr := os.ReadFile(sourceFile); rerr == nil {
			o.repo = strings.TrimSpace(string(b))
		}
	} else if abs, aerr := filepath.Abs(o.repo); aerr == nil {
		if err := os.MkdirAll(p.DeployDir(), 0o755); err != nil { // #nosec G301 -- deployment directory in the repository
			fmt.Fprintf(cmd.ErrOrStderr(), "warning: could not create %s: %v\n", p.DeployDir(), err)
		} else if err := os.WriteFile(sourceFile, []byte(abs+"\n"), 0o644); err != nil { // #nosec G306 -- holds the repository path only
			fmt.Fprintf(cmd.ErrOrStderr(), "warning: could not record the repository path in %s: %v\n", sourceFile, err)
		}
	}
	var s *spec.Spec
	var r *pipeline.Run
	if destroy {
		if s, err = o.loadSpec(p); err != nil {
			return nil, nil, nil, err
		}
		s, r, err = p.Prepare(cmd.Context(), o.repo, s.Environment, s.Target, false, false, true)
	} else {
		if o.repo == "" {
			return nil, nil, nil, fmt.Errorf("first deployment of %s: pass the repository path, e.g. infra-pilot deploy ../test-repos/%s", p.App, p.App)
		}
		t, terr := o.resolveTarget(cmd, c, p)
		if terr != nil {
			return nil, nil, nil, terr
		}
		s, r, err = p.Prepare(cmd.Context(), o.repo, o.env, t, o.redraft, o.regenerate, false)
	}
	return p, s, r, err
}

func finish(cmd *cobra.Command, o *opts, p *pipeline.P, s *spec.Spec, r *pipeline.Run) error {
	// An empty plan needs no approval: Finish reports "up to date" / "nothing to destroy".
	if !pipeline.NoChanges(r) && !approval.IsTerminal(os.Stdin) && os.Getenv(approval.DelegatedEnv) == "" {
		fmt.Fprintf(cmd.OutOrStdout(), "\n  Plan ready (run %s). To approve, run in your terminal:  infra-pilot apply %s\n", r.ID, p.App)
		return nil
	}
	if r.Gates != nil && r.Gates.Blocked {
		return fmt.Errorf("plan is blocked by the checks; see %s", (&url.URL{Scheme: "file", Path: filepath.Join(p.RunDir(r.ID), "review.html")}).String())
	}
	if o.open { // opt-in only; by default the card shows `infra-pilot show <app> --open`
		_ = report.Open(filepath.Join(p.RunDir(r.ID), "review.html"))
	}
	if err := p.Finish(cmd.Context(), s, r, os.Stdin); err != nil {
		return err
	}
	if r.Outcome == "cluster ready" {
		fmt.Fprintf(p.UIWriter(), "\n  %s %s cluster ready (stage 1 of 2); planning the workloads\n\n", p.Style().Green("✓"), p.App)
	}
	return nil
}

// conclude prints the result box of a finished deploy, apply or destroy and returns err
// marked as shown, so main does not repeat it. Runs that ended before they had a record (a
// bad argument, no spec), or that wait for approval elsewhere, keep the plain error line.
func conclude(cmd *cobra.Command, o *opts, p *pipeline.P, r *pipeline.Run, started time.Time, err error) error {
	if p == nil || r == nil || (err == nil && (r.Outcome == "awaiting approval" || (p.Cfg.PRMode() && !pipeline.NoChanges(r)))) {
		return err
	}
	p.FlushPhases()
	box := pipeline.ResultBox(p.Result(r, err), pipeline.BoxOptions{Elapsed: time.Since(started), Log: lastLog, Flags: launcherFlags(o), Style: p.Style()})
	fmt.Fprint(p.UIWriter(), "\n"+box)
	if err != nil {
		return shownError{err}
	}
	return nil
}

// launcherFlags are the flags a suggested command needs: --aws when the real-AWS config is used.
func launcherFlags(o *opts) string {
	if filepath.Base(o.configPath) == awsConfigName {
		return " --aws"
	}
	return ""
}

// display is how the concise output is drawn on w: colour and a live phase line only on a real
// terminal; one line per stage with --verbose.
func display(w io.Writer, verbose bool) pipeline.Display {
	d := pipeline.Display{Color: term.ColorEnabled(w), Live: !verbose && term.LiveEnabled(w), Phases: !verbose}
	if f, ok := w.(*os.File); ok && d.Live {
		if width, _, err := xterm.GetSize(f.Fd()); err == nil && width > 0 {
			d.Width = width
		}
	}
	return d
}

// plainEnv reports whether INFRA_PILOT_PLAIN asks for line output.
func plainEnv() bool {
	v := strings.ToLower(strings.TrimSpace(os.Getenv("INFRA_PILOT_PLAIN")))
	return v != "" && v != "0" && v != "false" && v != "no"
}

// stdinTTY and stdoutTTY are replaced in tests.
var (
	stdinTTY  = func() bool { return approval.IsTerminal(os.Stdin) }
	stdoutTTY = func() bool { return approval.IsTerminal(os.Stdout) }
)

// fullScreen reports whether deploy, apply and destroy open the full-screen UI: both stdin and
// stdout are terminals, line output was not asked for (--plain, INFRA_PILOT_PLAIN, --verbose),
// approval is not delegated, and the project does not approve through pull requests.
func (o *opts) fullScreen() bool {
	if o.plain || o.verbose || plainEnv() || o.events != nil || os.Getenv(approval.DelegatedEnv) != "" || os.Getenv("TERM") == "dumb" {
		return false
	}
	if !stdinTTY() || !stdoutTTY() || o.argErr != nil || (o.app == "" && o.repo == "") {
		return false
	}
	c, err := o.load()
	return err == nil && !c.PRMode()
}

// warnExpiredRisks names the risk-register entries (accepted_risks) that have expired: their
// findings block again, so a plan or deploy says why before the gates run.
func warnExpiredRisks(w io.Writer, c *config.Config, now time.Time) {
	for _, e := range c.ExpiredRisks(now) {
		fmt.Fprintf(w, "warning: %s: its findings block again; renew it with a reason or remove it (infra-pilot.yaml)\n", e)
	}
}

func planCmd(o *opts) *cobra.Command {
	cmd := &cobra.Command{
		Use:   "plan [repo-path | app-name]",
		Args:  cobra.MaximumNArgs(1),
		Short: "Run everything up to approval: spec, generate, build, plan, gates, AI review",
		RunE: func(cmd *cobra.Command, args []string) error {
			o.useArg(args)
			p, _, r, err := prepare(cmd, o, false)
			if err == nil && r.Gates != nil && r.Gates.Blocked {
				return fmt.Errorf("plan is blocked by validation gates; see the review")
			}
			if err == nil {
				fmt.Fprintf(cmd.OutOrStdout(), "\n  Review: %s\n  Approve: infra-pilot apply %s\n", (&url.URL{Scheme: "file", Path: filepath.Join(p.RunDir(r.ID), "review.html")}).String(), p.App)
			}
			return err
		},
	}
	appFlags(cmd, o, true)
	cmd.Flags().BoolVar(&o.redraft, "redraft", false, "redraft deploy.yaml even if it exists")
	cmd.Flags().BoolVar(&o.regenerate, "regenerate", false, "regenerate Terraform even if it exists")
	cmd.Flags().IntVar(&o.maxRemediations, "max-remediations", -1, "self-remediation attempts when gates block (0 disables; default from infra-pilot.yaml)")
	return cmd
}

func deployCmd(o *opts) *cobra.Command {
	cmd := &cobra.Command{
		Use:   "deploy [repo-path | app-name]",
		Args:  cobra.MaximumNArgs(1),
		Short: "Single click: spec, generate, build, plan, gates, AI review, then your approval, apply and health checks",
		Long:  "Single click: spec, generate, build, plan, gates, AI review, then your approval, apply and health checks.\n\n" + screenHelp,
		RunE: func(cmd *cobra.Command, args []string) error {
			o.useArg(args)
			if o.fullScreen() {
				return runFullScreen(cmd, o, tui.ActionDeploy)
			}
			started := time.Now()
			p, r, err := deploy(cmd, o)
			return conclude(cmd, o, p, r, started, err)
		},
	}
	appFlags(cmd, o, true)
	cmd.Flags().BoolVar(&o.noWait, "no-wait", false, "pr mode: raise the pull request and exit without waiting for approval")
	cmd.Flags().BoolVar(&o.redraft, "redraft", false, "redraft deploy.yaml even if it exists")
	cmd.Flags().BoolVar(&o.regenerate, "regenerate", false, "regenerate Terraform even if it exists")
	cmd.Flags().IntVar(&o.maxRemediations, "max-remediations", -1, "self-remediation attempts when gates block (0 disables; default from infra-pilot.yaml)")
	cmd.Flags().BoolVar(&o.open, "open", false, "also open the review in the browser")
	return cmd
}

// deploy is the whole deploy flow (shared by `deploy` and `ui`): prepare, approve and apply,
// stage 2 of a first Kubernetes deploy, then self-healing. It returns the last pipeline and
// run (nil when it stopped before a run existed) for the result box.
func deploy(cmd *cobra.Command, o *opts) (*pipeline.P, *pipeline.Run, error) {
	p, s, r, err := prepare(cmd, o, false)
	if err != nil {
		return p, r, err
	}
	if p.Cfg.PRMode() && !pipeline.NoChanges(r) { // an empty plan needs no pull request
		return p, r, prFinish(cmd, o, p, s, r)
	}
	err = finish(cmd, o, p, s, r)
	if err == nil && r.Outcome == "cluster ready" {
		// Stage 2 of a first Kubernetes deploy: the cluster exists, so the workloads can be planned.
		o.redraft, o.regenerate = false, false
		if p, s, r, err = prepare(cmd, o, false); err != nil {
			return p, r, err
		}
		err = finish(cmd, o, p, s, r)
	}
	if sp, sr, serr, ok := destroyAfterStop(cmd, o, p, r, err); ok {
		return sp, sr, serr
	}
	return selfHeal(cmd, o, p, s, r, err)
}

// destroyAfterStop runs the normal destroy flow (plan; it must only delete; apply) when the
// engineer chose destroy after stopping an apply. That choice is the approval: same human,
// method terminal or tui, reference "chosen after interrupting apply of run <id>". ok is false
// when err is not such a choice. The result box then shows the destroy run.
func destroyAfterStop(cmd *cobra.Command, o *opts, p *pipeline.P, r *pipeline.Run, err error) (*pipeline.P, *pipeline.Run, error, bool) {
	var stopped *pipeline.StoppedError
	if !errors.As(err, &stopped) || stopped.Decision != pipeline.StopDestroy {
		return p, r, err, false
	}
	do := *o
	do.afterStop, do.redraft, do.regenerate = stopped, false, false
	if do.app == "" && p != nil {
		do.app = p.App
	}
	dp, dr, derr := destroy(cmd, &do)
	if dp == nil || dr == nil { // the destroy did not get as far as a run: report the stopped one
		if derr == nil {
			derr = err
		}
		return p, r, fmt.Errorf("destroy after stopping run %s: %w", r.ID, derr), true
	}
	return dp, dr, derr, true
}

// destroy plans the removal of a deployment and applies it after approval (shared by `destroy` and `ui`).
func destroy(cmd *cobra.Command, o *opts) (*pipeline.P, *pipeline.Run, error) {
	p, s, r, err := prepare(cmd, o, true)
	if err != nil {
		return p, r, err
	}
	return p, r, finish(cmd, o, p, s, r)
}

// applyLatest approves and applies the latest prepared plan, then self-heals (shared by
// `apply` and the full-screen UI).
func applyLatest(cmd *cobra.Command, o *opts) (*pipeline.P, *pipeline.Run, error) {
	p, _, err := o.pipeline(cmd)
	if err != nil {
		return nil, nil, err
	}
	if p.Cfg.PRMode() {
		return nil, nil, fmt.Errorf("approval.mode is pr: approve the pull request on GitHub (see `infra-pilot pr %s`)", p.App)
	}
	r, err := p.LoadRun(o.run)
	if err != nil {
		return nil, nil, err
	}
	if !pipeline.Approvable(r) {
		return nil, nil, fmt.Errorf("run %s is %q, not awaiting approval; run `infra-pilot plan` again", r.ID, r.Outcome)
	}
	s, err := o.loadSpec(p)
	if err != nil {
		return nil, nil, err
	}
	err = finish(cmd, o, p, s, r)
	if sp, sr, serr, ok := destroyAfterStop(cmd, o, p, r, err); ok {
		return sp, sr, serr
	}
	return selfHeal(cmd, o, p, s, r, err)
}

func applyCmd(o *opts) *cobra.Command {
	cmd := &cobra.Command{
		Use:   "apply [repo-path | app-name]",
		Args:  cobra.MaximumNArgs(1),
		Short: "Approve (in your terminal) and apply the latest prepared plan, then verify health",
		Long:  "Approve (in your terminal) and apply the latest prepared plan, then verify health.\n\n" + screenHelp,
		RunE: func(cmd *cobra.Command, args []string) error {
			o.useArg(args)
			if o.fullScreen() {
				return runFullScreen(cmd, o, tui.ActionApply)
			}
			started := time.Now()
			p, r, err := applyLatest(cmd, o)
			return conclude(cmd, o, p, r, started, err)
		},
	}
	appFlags(cmd, o, false)
	cmd.Flags().StringVar(&o.run, "run", "", "run id (default: latest)")
	cmd.Flags().BoolVar(&o.open, "open", false, "also open the review in the browser")
	return cmd
}

func destroyCmd(o *opts) *cobra.Command {
	cmd := &cobra.Command{
		Use:   "destroy [repo-path | app-name]",
		Args:  cobra.MaximumNArgs(1),
		Short: "Plan the removal of a deployment and apply it after your approval",
		Long:  "Plan the removal of a deployment and apply it after your approval.\n\n" + screenHelp,
		RunE: func(cmd *cobra.Command, args []string) error {
			o.useArg(args)
			if o.fullScreen() {
				return runFullScreen(cmd, o, tui.ActionDestroy)
			}
			started := time.Now()
			p, r, err := destroy(cmd, o)
			return conclude(cmd, o, p, r, started, err)
		},
	}
	appFlags(cmd, o, false)
	cmd.Flags().BoolVar(&o.open, "open", false, "also open the review in the browser")
	return cmd
}

func diagnoseCmd(o *opts) *cobra.Command {
	cmd := &cobra.Command{
		Use:   "diagnose [repo-path | app-name]",
		Args:  cobra.MaximumNArgs(1),
		Short: "Re-check health of the latest applied deployment; the AI diagnoses failures and may prepare a corrected plan (never applied without approval)",
		RunE: func(cmd *cobra.Command, args []string) error {
			o.useArg(args)
			p, _, err := o.pipeline(cmd)
			if err != nil {
				return err
			}
			s, err := o.loadSpec(p)
			if err != nil {
				return err
			}
			return p.DiagnoseLatest(cmd.Context(), s)
		},
	}
	appFlags(cmd, o, false)
	return cmd
}

// resolveTarget picks the cloud and runtime: an explicit --target, the target already in
// deploy.yaml, or (auto) the AI's choice by fit and cost.
func (o *opts) resolveTarget(cmd *cobra.Command, c *config.Config, p *pipeline.P) (spec.Target, error) {
	out := p.UIWriter()
	existing, specErr := spec.Load(p.SpecPath())
	if specErr != nil && !o.redraft {
		// A first staging deploy is derived from the reviewed dev spec: same cloud and runtime.
		if base := p.BaseSpecPath(o.env); base != "" {
			existing, specErr = spec.Load(base)
		}
	}
	if o.target != "auto" {
		t, err := o.targetSpec(c)
		if err == nil && specErr == nil && (existing.Target.Cloud != t.Cloud || existing.Target.Runtime != t.Runtime) {
			fmt.Fprintf(out, "  • target changed to %s:%s: redrafting the spec\n", t.Cloud, t.Runtime)
			o.redraft = true
		}
		return t, err
	}
	if specErr == nil && !o.redraft {
		p.StageDone(pipeline.Stage{Name: "target", Status: "ok", Detail: fmt.Sprintf("%s:%s (from deploy.yaml; --target to change)", existing.Target.Cloud, existing.Target.Runtime)})
		return existing.Target, nil
	}
	started := time.Now()
	prof, err := scan.Scan(o.repo)
	if err != nil {
		return spec.Target{}, err
	}
	if err := scan.CheckDeployable(o.repo, prof); err != nil {
		return spec.Target{}, err
	}
	prov, err := llm.New(c.LLM)
	if err != nil {
		return spec.Target{}, err
	}
	prov = trace.Model(prov, c.LLM.Effort)
	target.Facts = generate.TargetFacts
	d, err := target.Choose(cmd.Context(), prov, c, prof)
	if err != nil {
		return spec.Target{}, fmt.Errorf("choosing the cloud and runtime: %w", err)
	}
	_ = target.SaveDecision(p.DeployDir(), d)
	if p.Out != p.UI { // the run log keeps the full decision
		fmt.Fprintf(p.Out, "target: %s\n  %s\n", d.Summary(), d.Reason)
	}
	note := "  " + p.Style().Dim("• target: "+d.Reason)
	if d.Adjusted != "" {
		note += "\n  " + p.Style().Dim("  adjusted: "+d.Adjusted)
	}
	for _, w := range d.Warnings {
		note += "\n  " + p.Style().Dim("  check: "+w)
	}
	fmt.Fprintln(out, note)
	p.StageDone(pipeline.Stage{Name: "target", Status: "ok", Detail: d.Summary(), Duration: time.Since(started)})
	o.target = d.Cloud + ":" + d.Runtime
	return o.targetSpec(c)
}

// selfHeal runs the automatic fix loop after an approved deploy failed its end-to-end checks:
// apply the diagnosed fix, re-plan, apply (automatically only for wiring-only changes that pass
// every control), and verify again, up to approval.auto_fix_rounds times.
func selfHeal(cmd *cobra.Command, o *opts, p *pipeline.P, s *spec.Spec, r *pipeline.Run, err error) (*pipeline.P, *pipeline.Run, error) {
	max := p.Cfg.Approval.AutoFixRounds
	if err == nil || r.Approval == nil || r.Diagnosis == nil || max < 1 {
		return p, r, err
	}
	base := r.Approval
	out := p.UIWriter()
	for round := 1; round <= max; round++ {
		d := r.Diagnosis
		if d == nil {
			return p, r, err
		}
		before := s // ApplyFix writes deploy.yaml; prepare below loads the new spec into a new value
		wrote, ferr := p.ApplyFix(s, r)
		if ferr != nil || !wrote {
			if ferr != nil {
				fmt.Fprintf(out, "\n  ✗ self-healing stopped: %v\n", ferr)
			} else {
				fmt.Fprintf(out, "\n  ✗ self-healing stopped: no automatic fix (%s: %s)\n", llm.PrintableText(d.FixType), llm.PrintableText(d.RootCause))
			}
			return p, r, err
		}
		fmt.Fprintf(out, "\n  ↻ self-healing round %d/%d — %s\n    fix (%s) applied; re-planning\n\n", round, max, llm.PrintableText(d.RootCause), d.FixType)
		p.Emit(pipeline.Event{Kind: pipeline.EventFixRound, Round: round, Max: max, Detail: llm.PrintableText(d.RootCause)})
		o.redraft, o.regenerate = false, false
		prevP, prevR := p, r
		if p, s, r, err = prepare(cmd, o, false); err != nil {
			if p == nil || r == nil { // keep the last run for the result box
				p, r = prevP, prevR
			}
			return p, r, err
		}
		// autoApprove refuses outside dev, for Dockerfile fixes and for spec diffs that touch an
		// image, command, env, exposure, files or ports; Apply then asks a human with the reason.
		p.Fix = &pipeline.AutoFix{Round: round, Max: max, Base: base, FixType: d.FixType, Before: before, After: s}
		if err = finish(cmd, o, p, s, r); err == nil {
			if r.Outcome == "awaiting approval" { // the fix plan waits for a human elsewhere
				fmt.Fprintf(p.UIWriter(), "  self-healing paused: the fix plan (run %s) needs your approval\n", r.ID)
				return p, r, nil
			}
			fmt.Fprintf(p.UIWriter(), "  %s healed after %d round(s)\n", p.Style().Green("✓"), round)
			return p, r, nil
		}
		out = p.UIWriter()
	}
	return p, r, err
}

// openCmd restarts the local port-forwards of a deployed application (Kubernetes on the
// emulator) and prints its public URLs. Registered in main.go: root.AddCommand(openCmd(o)).
func openCmd(o *opts) *cobra.Command {
	cmd := &cobra.Command{
		Use:   "open [repo-path | app-name]",
		Args:  cobra.MaximumNArgs(1),
		Short: "Print the public URL of a deployed application (restarts its local port-forward on the emulator)",
		RunE: func(cmd *cobra.Command, args []string) error {
			o.useArg(args)
			p, _, err := o.pipeline(cmd)
			if err != nil {
				return err
			}
			s, err := o.loadSpec(p)
			if err != nil {
				return err
			}
			urls, err := p.Open(cmd.Context(), s)
			if err != nil {
				return err
			}
			for _, u := range urls {
				fmt.Fprintln(cmd.OutOrStdout(), u)
			}
			return nil
		},
	}
	appFlags(cmd, o, false)
	return cmd
}

// ensureLocal makes sure the local environment is ready before a run, so the user never has
// to start Docker or the cloud emulators by hand: it starts Docker Desktop (macOS) and the
// pinned emulators when they are needed and not running.
func ensureLocal(ctx context.Context, c *config.Config, out io.Writer) error {
	// Docker is needed for image builds even when no emulator is used (real clouds).
	if err := ensureDocker(ctx, out); err != nil {
		return err
	}
	if !c.Targets.AWS.Emulator && !c.Targets.GCP.Emulator {
		return nil
	}
	warnMemoryPressure(ctx, out)
	if emulatorsHealthy(c) {
		return nil
	}
	fmt.Fprintln(out, "==> starting local cloud emulators")
	compose := filepath.Join(c.Root, "local", "compose.yaml")
	if _, err := execx.Run(ctx, execx.Cmd{Name: "docker", Args: []string{"compose", "-f", compose, "up", "-d"}, Timeout: 5 * time.Minute}); err != nil {
		return fmt.Errorf("could not start the emulators: %w", err)
	}
	if waitUntil(ctx, 60*time.Second, func() bool { return emulatorsHealthy(c) }, "") == nil {
		return nil
	}
	// Seen after a Docker Desktop restart: the container is up but its port forwarding is stale.
	// Restarting the emulator containers re-creates the forwarding.
	fmt.Fprintln(out, "==> emulators unreachable from the host: restarting them once")
	if _, err := execx.Run(ctx, execx.Cmd{Name: "docker", Args: []string{"compose", "-f", compose, "restart"}, Timeout: 3 * time.Minute}); err != nil {
		return fmt.Errorf("could not restart the emulators: %w", err)
	}
	return waitUntil(ctx, 90*time.Second, func() bool { return emulatorsHealthy(c) }, "the emulators did not become reachable; restart Docker Desktop and retry")
}

func ensureDocker(ctx context.Context, out io.Writer) error {
	if dockerUp(ctx) {
		return nil
	}
	if runtime.GOOS != "darwin" {
		return fmt.Errorf("docker is not running: start it and retry")
	}
	fmt.Fprintln(out, "==> starting Docker Desktop")
	octx, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()
	if err := exec.CommandContext(octx, "open", "-a", "Docker").Run(); err != nil {
		return fmt.Errorf("docker is not running and could not be started: %w", err)
	}
	return waitUntil(ctx, 3*time.Minute, func() bool { return dockerUp(ctx) }, "Docker Desktop did not start in time")
}

func dockerUp(ctx context.Context) bool {
	_, err := execx.Run(ctx, execx.Cmd{Name: "docker", Args: []string{"info", "--format", "{{.ServerVersion}}"}, Timeout: 20 * time.Second})
	return err == nil
}

// healthy reports whether every emulator the configuration uses answers HTTP.
func emulatorsHealthy(c *config.Config) bool {
	client := &http.Client{Timeout: 3 * time.Second}
	check := func(url string) bool {
		resp, err := client.Get(url)
		if err != nil {
			return false
		}
		_ = resp.Body.Close() // explicit (gosec G104): a close error does not change the health answer
		return resp.StatusCode < 500
	}
	if c.Targets.AWS.Emulator && !check(c.Targets.AWS.Endpoint+"/_floci/health") {
		return false
	}
	if c.Targets.GCP.Emulator && c.Targets.GCP.Endpoint != "" && !check(c.Targets.GCP.Endpoint+"/") {
		return false
	}
	return true
}

func waitUntil(ctx context.Context, d time.Duration, ok func() bool, msg string) error {
	deadline := time.Now().Add(d)
	for !ok() {
		if time.Now().After(deadline) {
			return fmt.Errorf("%s", msg)
		}
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-time.After(3 * time.Second):
		}
	}
	return nil
}

// warnMemoryPressure warns when macOS is already swapping heavily: runs become very slow
// (observed: a 1-minute AI call taking 24 minutes) and Docker's memory share should be lowered.
func warnMemoryPressure(ctx context.Context, out io.Writer) {
	if runtime.GOOS != "darwin" {
		return
	}
	sctx, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()
	b, err := exec.CommandContext(sctx, "sysctl", "-n", "vm.swapusage").Output()
	if err != nil {
		return
	}
	var total, used float64
	if _, err := fmt.Sscanf(string(b), "total = %fM  used = %fM", &total, &used); err != nil || total == 0 {
		return
	}
	if used/total > 0.85 {
		fmt.Fprintf(out, "  ! the Mac is swapping heavily (%.1f of %.1f GB swap used): close apps or lower Docker's memory, or this run will be slow\n", used/1024, total/1024)
	}
}
