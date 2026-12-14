// Package pipeline wires the stages together and keeps the auditable run record:
// scan -> spec -> generate -> build -> plan -> gates -> review -> approve -> apply -> verify.
package pipeline

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
	"sync"
	"time"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/build"
	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/fsutil"
	"infra-pilot/internal/gates"
	"infra-pilot/internal/generate"
	"infra-pilot/internal/health"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/memory"
	"infra-pilot/internal/remediate"
	"infra-pilot/internal/report"
	"infra-pilot/internal/scan"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/target"
	"infra-pilot/internal/tf"
	"infra-pilot/internal/trace"
)

// P holds everything a pipeline invocation needs.
type P struct {
	// Fix is set by the self-healing loop for automatic fix rounds (nil otherwise).
	Fix  *AutoFix
	Cfg  *config.Config
	App  string
	Out  io.Writer // detailed progress and logs (run log; also the terminal with --verbose)
	UI   io.Writer // concise lines for the engineer (stage results, approval summary, outcome)
	llmP llm.Provider
	// ApplyHook replaces the apply step (tests of approval flows only).
	ApplyHook func(context.Context, *spec.Spec, *Run, *approval.Record) error
	// LiveURLs replaces reading the current public URLs of a no-change run (tests only; default Open).
	LiveURLs func(context.Context, *spec.Spec) ([]string, error)
	// GitHub overrides the runner used for git and gh (tests only).
	GitHub GitHubDeps
	// MaxRemediations overrides remediation.max_attempts when >= 0.
	MaxRemediations int
	// Events receives structured progress (infra-pilot ui only; nil for the CLI). See events.go.
	Events func(Event)
	// Trace records the step-by-step trace of each run (trace.jsonl; nil: no trace). See trace.go.
	Trace *trace.Tracer
	// ApproveFunc asks for human approval on screen instead of the terminal prompt (infra-pilot ui
	// only). Blocked plans never reach it; delegated and auto-fix approvals do not use it.
	ApproveFunc ApproveFunc
	// Display says how the concise output is drawn (colour, live phase line); see output.go.
	Display Display
	// DecideStop asks keep-or-destroy on screen after an apply was stopped (infra-pilot ui only;
	// nil: the terminal prompt when stdin is a terminal, else keep). See interrupt.go.
	DecideStop DecideStopFunc
	// AfterStop is set on the destroy run that the engineer chose after stopping an apply: the
	// destroy plan is approved by that choice (same human and method) if it only deletes.
	AfterStop *StoppedError
	// StateListHook replaces `terraform state list` after a stopped apply (tests only).
	StateListHook func(context.Context) ([]string, error)
	probe         *LockProbe // replaces the stale-lock checks (tests only)
	learn         *learning  // experience memory (see memory.go)
	progMu        sync.Mutex
	progr         *progress
}

func New(cfg *config.Config, app string, out io.Writer) *P {
	return &P{Cfg: cfg, App: app, Out: out, UI: out, MaxRemediations: -1}
}

// WithProvider injects the AI provider (used by tests and harnesses).
func (p *P) WithProvider(pr llm.Provider) *P { p.llmP = pr; return p }

func (p *P) maxRemediations() int {
	if p.MaxRemediations >= 0 {
		return p.MaxRemediations
	}
	return p.Cfg.MaxRemediations()
}

// ---------------------------------------------------------------- layout

func (p *P) DeployDir() string { return filepath.Join(p.Cfg.Root, "deployments", p.App) }
func (p *P) SpecPath() string  { return filepath.Join(p.DeployDir(), "deploy.yaml") }
func (p *P) TFDir() string     { return filepath.Join(p.DeployDir(), "terraform") }
func (p *P) RunsDir() string   { return filepath.Join(p.Cfg.Root, ".infra-pilot", "runs", p.App) }
func (p *P) RunDir(id string) string {
	return filepath.Join(p.RunsDir(), id)
}

func (p *P) step(f string, a ...any) { fmt.Fprintf(p.Out, "\n==> "+f+"\n", a...) }

func (p *P) provider() (llm.Provider, error) {
	if p.llmP == nil {
		pr, err := llm.New(p.Cfg.LLM)
		if err != nil {
			return nil, err
		}
		// llm.New already retries transient failures (internal/llm/retry.go); log them to p.Out.
		p.llmP = retryLog(pr, p.Out)
	}
	return trace.Model(p.llmP, p.Cfg.LLM.Effort), nil
}

// ExecEnv returns environment variables for Terraform, cloud CLIs and scanners (both clouds).
// TF_VAR_region (variable "region" in the generated AWS providers.tf) is the deployment's own
// target.region when deploy.yaml sets one; later entries win over target.ExecEnv's default.
func (p *P) ExecEnv() []string {
	env := target.ExecEnv(p.Cfg)
	if s, err := spec.Load(p.SpecPath()); err == nil && s.Target.Cloud == "aws" && s.Target.Region != "" {
		env = append(env, "TF_VAR_region="+s.Target.Region)
	}
	return env
}

func (p *P) tf(log io.Writer) *tf.Runner {
	return &tf.Runner{Bin: p.Cfg.IaC.Binary, Dir: p.TFDir(), Env: p.ExecEnv(), Timeout: p.Cfg.IaC.Timeout, Log: log, Parallelism: p.parallelism(0)}
}

// ---------------------------------------------------------------- run record

type Stage struct {
	Name     string        `json:"name"`
	Status   string        `json:"status"`
	Detail   string        `json:"detail,omitempty"`
	Duration time.Duration `json:"duration_ns"`
}

type Run struct {
	ID           string                  `json:"id"`
	App          string                  `json:"app"`
	Environment  string                  `json:"environment"`
	Kind         string                  `json:"kind"`            // deploy | destroy
	Phase        string                  `json:"phase,omitempty"` // "platform": stage 1 of a first Kubernetes deploy (cluster only)
	Repo         string                  `json:"repo,omitempty"`
	Started      time.Time               `json:"started"`
	Stages       []Stage                 `json:"stages"`
	LLM          []*llm.Response         `json:"llm_calls,omitempty"`
	Functions    []build.FunctionPackage `json:"functions,omitempty"`
	Bundle       *build.Bundle           `json:"bundle,omitempty"`         // compose-host source bundle
	Settings     *build.ParamReport      `json:"stack_settings,omitempty"` // compose-host SSM parameter names (never values)
	Images       []build.Image           `json:"images,omitempty"`
	Plan         *tf.Summary             `json:"plan,omitempty"`
	Gates        *gates.Report           `json:"gates,omitempty"`
	Cost         *tf.Cost                `json:"cost,omitempty"` // built-in estimate (Infracost total when it ran)
	Review       *report.Review          `json:"review,omitempty"`
	Fingerprint  string                  `json:"plan_fingerprint,omitempty"`
	Approval     *approval.Record        `json:"approval,omitempty"`
	Health       []health.Check          `json:"health,omitempty"`
	Live         []string                `json:"live_urls,omitempty"` // current public URLs of a no-change run (from terraform output)
	PR           *PRRecord               `json:"pull_request,omitempty"`
	Remediations []remediate.Attempt     `json:"remediations,omitempty"`
	Diagnosis    *remediate.Diagnosis    `json:"diagnosis,omitempty"`
	Stopped      *StopRecord             `json:"stopped,omitempty"` // the apply was stopped by the engineer (interrupt.go)
	Outcome      string                  `json:"outcome"`
	start        map[string]time.Time
	onEnd        func(Stage)  // concise terminal line per stage
	onBegin      func(string) // stage-begin event (infra-pilot ui)
	mu           sync.Mutex   // guards start/Stages when stages run concurrently
}

func (p *P) newRun(env, kind string) (*Run, error) {
	// Run artefacts (plan, logs, review) are owner-only. A second run started in the same second
	// gets its own directory (<id>-2, ...) instead of sharing this one.
	id, err := fsutil.MkdirUnique(p.RunsDir(), time.Now().UTC().Format("20060102T150405Z"), 0o700)
	if err != nil {
		return nil, err
	}
	r := &Run{ID: id, App: p.App, Environment: env, Kind: kind, Started: time.Now().UTC(), start: map[string]time.Time{}, onEnd: p.stageLine, onBegin: p.stageBegin}
	p.emit(Event{Kind: EventRunStarted, RunID: id, RunKind: kind})
	return r, nil
}

func (r *Run) begin(n string) {
	r.mu.Lock()
	if r.start == nil {
		r.start = map[string]time.Time{}
	}
	r.start[n] = time.Now()
	r.mu.Unlock()
	if r.onBegin != nil {
		r.onBegin(n)
	}
}
func (r *Run) end(n, status, detail string) {
	r.mu.Lock()
	st := Stage{Name: n, Status: status, Detail: detail, Duration: time.Since(r.start[n])}
	r.Stages = append(r.Stages, st)
	r.mu.Unlock()
	if r.onEnd != nil {
		r.onEnd(st)
	}
}

func (p *P) save(r *Run) error {
	p.Trace.Outcome(r.ID, r.Outcome)
	b, _ := json.MarshalIndent(r, "", "  ")
	if err := fsutil.WriteAtomic(filepath.Join(p.RunDir(r.ID), "run.json"), b, 0o600); err != nil {
		return err
	}
	if r.Outcome != "" && !Approvable(r) {
		defer p.pruneRuns() // runs.keep (scale.go); after "latest" is updated
	}
	// Run IDs are UTC timestamps: never move "latest" back to an older run. The read-compare-write
	// is serialised per app so two processes cannot interleave it.
	unlock, err := p.lockApp(context.Background())
	if err != nil {
		return err
	}
	defer unlock()
	latest := filepath.Join(p.RunsDir(), "latest")
	if cur, err := os.ReadFile(latest); err == nil && strings.TrimSpace(string(cur)) > r.ID { // #nosec G304 -- "latest" pointer in the app's runs directory
		return nil
	}
	return fsutil.WriteAtomic(latest, []byte(r.ID), 0o600)
}

// lockApp takes the per-app lock that guards the "latest" pointer and state.json across
// processes. Hold it only for a short read-modify-write, never across a deploy.
func (p *P) lockApp(ctx context.Context) (func(), error) {
	return fsutil.Lock(ctx, filepath.Join(p.RunsDir(), ".lock"))
}

// warn reports a non-fatal problem (a record that could not be written) on the concise output,
// or on the detailed output when there is no concise one.
func (p *P) warn(f string, a ...any) {
	w := p.Out
	if p.UI != nil {
		w = p.ui()
	}
	if w != nil {
		fmt.Fprintf(w, "  warning: "+f+"\n", a...)
	}
}

// saveOrWarn saves the run record where the caller is already failing: a write error is reported
// rather than replacing the original error.
func (p *P) saveOrWarn(r *Run) {
	if err := p.save(r); err != nil {
		p.warn("could not save run record %s: %v", r.ID, err)
	}
}

// openRunLog opens a log file in the run directory. If it cannot be opened the step still runs:
// the log goes to io.Discard and a warning is shown (a nil *os.File would fail every write).
func (p *P) openRunLog(path string, flag int) io.WriteCloser {
	f, err := os.OpenFile(path, flag, 0o600) // #nosec G304 -- log of the run directory created by newRun
	if err != nil {
		p.warn("could not open %s (%v); continuing without it", filepath.Base(path), err)
		return nopCloser{io.Discard}
	}
	return f
}

type nopCloser struct{ io.Writer }

func (nopCloser) Close() error { return nil }

// LoadRun reads a run record (id "" = latest).
func (p *P) LoadRun(id string) (*Run, error) {
	if id == "" {
		b, err := os.ReadFile(filepath.Join(p.RunsDir(), "latest"))
		if err != nil {
			return nil, fmt.Errorf("no runs for %s yet", p.App)
		}
		id = strings.TrimSpace(string(b))
	}
	b, err := os.ReadFile(filepath.Join(p.RunDir(id), "run.json"))
	if err != nil {
		return nil, err
	}
	r := &Run{start: map[string]time.Time{}}
	return r, json.Unmarshal(b, r)
}

// ---------------------------------------------------------------- stages

// Spec scans the repository and drafts deploy.yaml (unless it exists and force is false).
func (p *P) Spec(ctx context.Context, repo, env string, target spec.Target, force bool) (*spec.Spec, error) {
	if _, err := os.Stat(p.SpecPath()); err == nil && !force {
		p.step("using existing %s (pass --force to redraft)", rel(p.Cfg.Root, p.SpecPath()))
		s, err := spec.Load(p.SpecPath())
		if err != nil {
			return nil, err
		}
		return s, s.Validate()
	}
	if !force {
		if s, ok, err := p.deriveSpec(env); ok || err != nil {
			return s, err
		}
	}
	p.step("scan %s", repo)
	prof, err := scan.Scan(repo)
	if err != nil {
		return nil, err
	}
	if err := scan.CheckDeployable(repo, prof); err != nil {
		return nil, err
	}
	if err := os.MkdirAll(p.DeployDir(), 0o755); err != nil { // #nosec G301 -- deployment directory in the repository
		return nil, err
	}
	pb, _ := json.MarshalIndent(prof, "", "  ")
	_ = os.WriteFile(filepath.Join(p.DeployDir(), "app-profile.json"), pb, 0o644) // #nosec G306 -- repository source file (Terraform/YAML/docs) meant to be reviewed and committed; holds no secret values (gitleaks gate); the profile records variable names, never values
	fmt.Fprintf(p.Out, "    %d services, %d datastores, %d functions\n", len(prof.Services), len(prof.Datastores), len(prof.Functions))

	prov, err := p.provider()
	if err != nil {
		return nil, err
	}
	p.step("AI drafts deploy.yaml (%s)", prov.Name())
	prov = p.withLessons(ctx, prov, "spec", append(memory.TagsFromProfile(prof), "target:"+target.Cloud+"/"+target.Runtime))
	s, usage, err := generate.DraftSpec(ctx, prov, p.Cfg, prof, p.App, env, target)
	p.logUsage(usage)
	if err != nil {
		return nil, err
	}
	s.Notes = append(s.Notes, p.applyProfile(s)...)
	s.Notes = append(s.Notes, unprivilegedPorts(s)...)
	if err := s.Save(p.SpecPath()); err != nil {
		return nil, err
	}
	p.saveAIDraft() // keep the AI's draft so engineer corrections can be learned
	fmt.Fprintf(p.Out, "    wrote %s: %d services, %d datastores\n", rel(p.Cfg.Root, p.SpecPath()), len(s.Services), len(s.Datastores))
	for _, n := range s.Notes {
		fmt.Fprintf(p.Out, "    note: %s\n", n)
	}
	return s, nil
}

// Generate writes Terraform for the spec, with guard and validate/repair loop.
func (p *P) Generate(ctx context.Context, s *spec.Spec, force bool) error {
	if _, err := os.Stat(filepath.Join(p.TFDir(), "main.tf")); err == nil && !force {
		p.step("using existing %s (pass --regenerate to rewrite)", rel(p.Cfg.Root, p.TFDir()))
		return p.writeBackend(s)
	}
	prov, err := p.provider()
	if err != nil {
		return err
	}
	if err := p.writeBackend(s); err != nil {
		return err
	}
	if err := p.ensureState(ctx, s); err != nil {
		return err
	}
	args, err := p.initArgs(s)
	if err != nil {
		return err
	}
	p.step("AI generates Terraform from the module library (%s)", prov.Name())
	prov = p.withLessons(ctx, prov, "generate", p.runTags(s))
	notes, usage, err := generate.Terraform(ctx, prov, p.Cfg, s, p.TFDir(), p.tf(io.Discard), args)
	p.logUsage(usage)
	if len(usage) > 1 {
		p.record(ctx, memory.Event{Kind: memory.KindValidationRepair, Tags: p.runTags(s),
			Summary: fmt.Sprintf("generated Terraform needed %d repair(s) to validate", len(usage)-1),
			Data:    map[string]string{"notes": strings.Join(notes, " ")}})
	}
	if err != nil {
		return err
	}
	fmt.Fprintf(p.Out, "    wrote %s (validated, %d AI call(s))\n", rel(p.Cfg.Root, filepath.Join(p.TFDir(), "main.tf")), len(usage))
	for _, n := range notes {
		fmt.Fprintf(p.Out, "    note: %s\n", n)
	}
	return nil
}

func (p *P) logUsage(u generate.Usage) {
	for _, r := range u {
		fmt.Fprintf(p.Out, "    [ai] %s %s: %d in / %d out tokens, %s\n", r.Provider, r.Model, r.InputTokens, r.OutputTokens, r.Duration.Round(time.Second))
	}
}

func (p *P) backendFile() string { return filepath.Join(p.TFDir(), "backend.hcl") }

// initArgs returns the -backend-config values for terraform init: the committed backend.hcl
// (key, region, locking, encryption) plus settings resolved at run time that must not be committed,
// such as the AWS state bucket, whose name contains the account ID.
func (p *P) initArgs(s *spec.Spec) ([]string, error) {
	args := []string{p.backendFile()}
	t, err := target.For(p.Cfg, s.Target.Cloud)
	if err != nil {
		return nil, err
	}
	if s.Target.Cloud == "aws" {
		if err := target.ResolveAccount(context.Background(), p.Cfg); err != nil {
			return nil, err
		}
	}
	extra, err := target.BackendArgs(t)
	if err != nil {
		return nil, err
	}
	return append(args, extra...), nil
}

// writeBackend writes the deterministic providers.tf and backend.hcl for the spec's cloud.
func (p *P) writeBackend(s *spec.Spec) error {
	t, err := target.For(p.Cfg, s.Target.Cloud)
	if err != nil {
		return err
	}
	return target.WriteFiles(t, s, p.TFDir())
}

// ensureState creates the remote state bucket for the spec's cloud if needed.
func (p *P) ensureState(ctx context.Context, s *spec.Spec) error {
	t, err := target.For(p.Cfg, s.Target.Cloud)
	if err != nil {
		return err
	}
	return t.EnsureState(ctx, p.step)
}

// stateLocation describes where state lives, for progress output.
func (p *P) stateLocation(s *spec.Spec) string {
	if s.Target.Cloud == "gcp" {
		return "gs://" + p.Cfg.Targets.GCP.StateBucket + " (object-generation lock)"
	}
	return "s3://" + p.Cfg.AWSStateBucket() + " (native lock)"
}

// Build builds images for services with a build section (pushed to the target registry, or
// kept local for the GCP emulator) and packages function services into deterministic zips.
func (p *P) Build(ctx context.Context, s *spec.Spec, repo string, r *Run) error {
	needsImages, needsFunctions := false, false
	for _, sv := range s.Services {
		needsImages = needsImages || s.RegistryImage(sv)
		needsFunctions = needsFunctions || (s.EffectiveRuntime(sv) == "function" && sv.Function != nil)
	}
	varFile := filepath.Join(p.RunDir(r.ID), "images.tfvars.json")
	needsBundle := s.Target.Cloud == "aws" && build.ComposeHost(s)
	if !needsImages && !needsFunctions && !needsBundle {
		return build.WriteVarFile(varFile, nil)
	}
	logPath := filepath.Join(p.RunDir(r.ID), "build.log")
	log := p.openRunLog(logPath, os.O_CREATE|os.O_WRONLY|os.O_TRUNC)
	defer log.Close()
	b := &build.Builder{Cfg: p.Cfg, RepoDir: repo, Env: p.ExecEnv(), Log: log, DeployDir: p.DeployDir(), Cloud: s.Target.Cloud,
		Kubernetes: slices.Contains(s.RuntimesUsed(), "kubernetes")}
	var imgs []build.Image
	if needsImages {
		p.step("build images (%s)", map[bool]string{true: "kept local for the GCP emulator", false: "pushed to the " + s.Target.Cloud + " registry"}[s.Target.Cloud == "gcp" && p.Cfg.Targets.GCP.Emulator])
		for _, sv := range s.Services {
			if s.RegistryImage(sv) && sv.Build.Generate {
				prov, err := p.provider()
				if err != nil {
					return err
				}
				b.LLM = prov // source-only services: the AI writes the Dockerfile
				break
			}
		}
		var err error
		imgs, err = b.Build(ctx, s)
		r.Images = imgs
		for _, i := range imgs {
			fmt.Fprintf(p.Out, "    %s -> %s (%s)\n", i.Service, i.Ref, i.Took.Round(time.Second))
			if i.Generated {
				fmt.Fprintf(p.Out, "      generated Dockerfile: %s (%d attempt(s))\n", rel(p.Cfg.Root, i.Dockerfile), i.Attempts)
				for _, n := range i.Notes {
					fmt.Fprintf(p.Out, "      note: %s\n", n)
				}
			}
		}
		if err != nil {
			return fmt.Errorf("%w (log: %s)", err, rel(p.Cfg.Root, logPath))
		}
	}
	var pkgs []build.FunctionPackage
	if needsFunctions {
		p.step("package functions (deterministic zips)")
		var err error
		pkgs, err = b.Package(ctx, s)
		r.Functions = pkgs
		for _, f := range pkgs {
			fmt.Fprintf(p.Out, "    %s -> %s (%d bytes, deps: %s)\n", f.Service, rel(p.Cfg.Root, f.Path), f.Bytes, f.Deps)
		}
		if err != nil {
			return fmt.Errorf("%w (log: %s)", err, rel(p.Cfg.Root, logPath))
		}
	}
	if needsBundle {
		bd, err := p.packBundle(s, r, b)
		r.Bundle = bd
		if err != nil {
			return fmt.Errorf("%w (log: %s)", err, rel(p.Cfg.Root, logPath))
		}
	}
	return build.WriteAllVars(varFile, imgs, pkgs, r.Bundle)
}

// Plan creates the saved plan, runs the gates and the AI review, and writes review.md.
func (p *P) Plan(ctx context.Context, s *spec.Spec, r *Run, destroy bool) error {
	dir := p.RunDir(r.ID)
	log := p.openRunLog(filepath.Join(dir, "terraform.log"), os.O_CREATE|os.O_WRONLY|os.O_TRUNC)
	defer log.Close()
	defer p.markActive()()
	t := p.tf(log)

	r.begin("init")
	p.step("terraform init (state: %s)", p.stateLocation(s))
	if err := p.ensureState(ctx, s); err != nil {
		return err
	}
	args, err := p.initArgs(s)
	if err != nil {
		r.end("init", "failed", err.Error())
		return err
	}
	if err := t.Init(ctx, args...); err != nil {
		r.end("init", "failed", err.Error())
		return err
	}
	r.end("init", "ok", "")

	r.begin("static")
	if files, err := t.FmtCheck(ctx); err != nil || len(files) > 0 {
		r.end("static", "failed", fmt.Sprintf("not formatted: %v %v", files, err))
		return fmt.Errorf("terraform fmt: unformatted files %v", files)
	}
	if diags, err := t.Validate(ctx); err != nil || len(diags) > 0 {
		r.end("static", "failed", fmt.Sprint(diags, err))
		return fmt.Errorf("terraform validate failed: %v %v", diags, err)
	}
	r.end("static", "ok", "fmt + validate")

	r.begin("plan")
	kind := "plan"
	if destroy {
		kind = "destroy plan"
	}
	p.step("terraform %s", kind)
	planBin := filepath.Join(dir, "plan.bin")
	varFiles := []string{}
	if vf := filepath.Join(dir, "images.tfvars.json"); fileExists(vf) {
		varFiles = append(varFiles, vf)
	} else if prev := p.previousImages(r.ID); prev != "" && destroy {
		varFiles = append(varFiles, prev)
	}
	r.Phase = ""
	if !destroy {
		if label := p.clusterModule(); label != "" {
			// The Kubernetes provider is configured from the cluster's outputs, unknown until the
			// cluster exists: stage 1 creates the cluster, stage 2 the workloads.
			if addrs, err := t.StateList(ctx); err == nil && !hasModule(addrs, label) {
				r.Phase = "platform"
				t.Targets = p.platformTargets(label)
				p.say("  • first Kubernetes deploy: stage 1 creates the cluster, stage 2 the workloads (each approved)")
			}
		}
	}
	if err := p.planWithLockRelease(ctx, t, planBin, destroy, varFiles...); err != nil {
		r.end("plan", "failed", err.Error())
		return err
	}
	pj, err := t.ShowJSON(ctx, planBin)
	if err != nil {
		return err
	}
	planJSON := filepath.Join(dir, "plan.json")
	if err := os.WriteFile(planJSON, pj, 0o600); err != nil {
		return err
	}
	sum, err := tf.Summarise(pj)
	if err != nil {
		return err
	}
	r.Plan = sum
	r.Cost = p.estimateCost(pj, s)
	r.end("plan", "ok", PlanText(*sum))
	fmt.Fprintf(p.Out, "    %s", indent(sum.Text()))

	fp, err := tf.Fingerprint(planBin, filepath.Join(p.TFDir(), ".terraform.lock.hcl"))
	if err != nil {
		return err
	}
	r.Fingerprint = fp

	r.begin("gates")
	if destroy {
		r.Gates = &gates.Report{Environment: s.Environment, App: s.App}
		r.end("gates", "skipped", "destroy plan: controls apply to resources being created or changed")
	} else {
		p.step("validation gates (parallel): tflint, checkov, trivy, gitleaks, conftest, infracost")
		r.Gates = gates.Run(ctx, p.Cfg, gates.Inputs{TFDir: p.TFDir(), PlanJSON: planJSON, Env: s.Environment, App: s.App, ExecEnv: p.ExecEnv(), VarFiles: varFiles, RepoDir: r.Repo,
			Cloud: s.Target.Cloud, PublicServices: publicServices(s), CDNOriginBuckets: cdnOriginBuckets(s),
			Profile: p.profile(s), RealAWS: generate.RealAWS(p.Cfg, s), Datastores: datastoreNames(s)})
		b, a, adv := r.Gates.Counts()
		for _, tr := range r.Gates.Tools {
			fmt.Fprintf(p.Out, "    %-9s %-8s %d finding(s) %s\n", tr.Tool, tr.Status, tr.Findings, tr.Duration.Round(100*time.Millisecond))
		}
		fmt.Fprintf(p.Out, "    blocking %d · accepted (risk register) %d · verified false positive %d · advisory %d\n", b, a, r.Gates.VerifiedCount(), adv)
		status := "passed"
		if r.Gates.Blocked {
			status = "blocked"
		}
		r.end("gates", status, GatesText(b, a, adv))
		if r.Cost != nil {
			r.Cost.UseInfracost(r.Gates.MonthlyCost)
		}
	}

	r.begin("review")
	prov, err := p.provider()
	if err != nil {
		return err
	}
	p.step("AI risk review (%s)", prov.Name())
	rev, resp, err := report.RunReview(ctx, prov, s, sum, r.Gates)
	if resp != nil {
		r.LLM = append(r.LLM, resp)
		p.logUsage(generate.Usage{resp})
	}
	if err != nil {
		r.end("review", "failed", err.Error())
		return err
	}
	r.Review = rev
	r.end("review", "ok", rev.RiskLevel+" risk · "+Recommendation(rev.Recommendation))
	md := report.ReviewMarkdown(p.App, s.Environment, r.ID, s, sum, r.Gates, rev, fp, p.reviewContext(s.Environment))
	if err := os.WriteFile(filepath.Join(dir, "review.md"), []byte(md), 0o600); err != nil {
		return err
	}
	if r.Gates.Blocked {
		fmt.Fprintf(p.Out, "    BLOCKED: fix the blocking findings (see review) and re-run plan; approval is refused while blocked\n")
	}
	html, herr := p.WriteReport(ctx, r, s)
	if herr != nil {
		html = filepath.Join(dir, "review.md")
	}
	fmt.Fprintf(p.Out, "    risk %s · recommendation: %s\n    full review: %s  (infra-pilot show --app %s --open)\n", rev.RiskLevel, strings.ReplaceAll(rev.Recommendation, "_", " "), rel(p.Cfg.Root, html), p.App)
	return nil
}

// Apply asks for human approval in the terminal, verifies the fingerprint, applies the exact plan and verifies health.
// Apply asks for approval in the terminal (type yes), then applies (see ApplyApproved).
func (p *P) Apply(ctx context.Context, s *spec.Spec, r *Run, in *os.File) error {
	verb := "apply"
	if r.Kind == "destroy" {
		verb = "destroy"
	}
	p.hooks(r)
	p.FlushPhases() // the card and the prompt go below the finished phase lines
	if NoChanges(r) {
		return p.nothingToDo(ctx, s, r)
	}
	if !fileExists(p.ReportPath(r.ID)) {
		_, _ = report.Write(p.RunDir(r.ID), p.ReportInput(r, s))
	}
	base := approval.Record{RunID: r.ID, App: p.App, Environment: s.Environment, Fingerprint: r.Fingerprint, Recommendation: r.Review.Recommendation}
	blocked := r.Gates != nil && r.Gates.Blocked
	emulator := (s.Target.Cloud == "aws" && p.Cfg.Targets.AWS.Emulator) || (s.Target.Cloud == "gcp" && p.Cfg.Targets.GCP.Emulator)
	if p.AfterStop != nil { // destroy chosen after stopping an apply: that choice is the approval
		rec, err := p.afterStopApproval(r, base, blocked)
		if err != nil {
			r.Outcome = "not approved: " + err.Error()
			return err
		}
		fmt.Fprint(p.ui(), p.approvalSummary(r, s))
		p.say("\n  Approved by %s (%s): destroy %s", rec.Approver, rec.Method, rec.Reference)
		return p.applyFn()(ctx, s, r, rec)
	}
	rec, why := p.autoApprove(r, base, blocked)
	if rec != nil {
		fmt.Fprint(p.ui(), p.approvalSummary(r, s))
		p.say("\n  Approved automatically: %s", rec.Reference)
		return p.applyFn()(ctx, s, r, rec)
	} else if why != "" {
		p.say("\n  This fix needs your approval: %s", why)
	}
	rec, delegated, err := approval.Delegated(base, p.delegation(verb, s.Environment, blocked, emulator))
	if delegated && err == nil {
		fmt.Fprint(p.ui(), p.approvalSummary(r, s))
		p.say("\n  Approved by delegation: %s", rec.Reference)
	}
	if !delegated && p.ApproveFunc != nil {
		rec, err = approval.Ask(interactiveInput(in), base, blocked, func() (bool, error) {
			return p.ApproveFunc(ctx, p.approvalRequest(r, s, verb, why))
		})
	} else if !delegated {
		ain, interactive, done := approvalInput(in)
		rec, err = approval.ConfirmPrompt(ain, p.ui(), interactive, base, blocked, p.approvalSummary(r, s), p.approvalPrompt(s, verb))
		done()
	}
	if err != nil {
		r.Outcome = "not approved: " + err.Error()
		traceApproval(ctx, rec, "declined", err.Error())
		return err
	}
	return p.applyFn()(ctx, s, r, rec)
}

// applyFn returns the apply step (injectable for tests of the approval flows).
func (p *P) applyFn() func(context.Context, *spec.Spec, *Run, *approval.Record) error {
	if p.ApplyHook != nil {
		return p.ApplyHook
	}
	return p.ApplyApproved
}

// ApplyApproved applies a plan that a human has already approved (terminal or GitHub),
// after re-verifying that the plan is exactly the one approved, then verifies health.
func (p *P) ApplyApproved(ctx context.Context, s *spec.Spec, r *Run, rec *approval.Record) error {
	dir := p.RunDir(r.ID)
	planBin := filepath.Join(dir, "plan.bin")
	p.hooks(r)
	defer p.FlushPhases()
	defer p.markActive()()
	if g := p.prog(); g != nil && r.Kind == "destroy" {
		g.labels[PhaseDeploy] = "Destroy"
	}
	r.Approval = rec
	// approval.json is the audit trail of who approved what: refuse to apply without it.
	if err := approval.Save(filepath.Join(dir, "approval.json"), rec); err != nil {
		r.Outcome = "approval record not saved"
		return fmt.Errorf("approval record could not be written, not applying: %w", err)
	}
	traceApproval(ctx, rec, "approved", "")

	fp, err := tf.Fingerprint(planBin, filepath.Join(p.TFDir(), ".terraform.lock.hcl"))
	if err != nil {
		return err
	}
	if err := approval.Verify(rec, fp); err != nil {
		r.Outcome = err.Error()
		return err
	}
	if r.Kind != "destroy" && s.Target.Cloud == "aws" && build.ComposeHost(s) {
		// After approval, before apply: the host builds its .env from these at first boot, and
		// downloads the bundle (uploaded now when its bucket exists, else right after the apply).
		if err := p.ensureStackSettings(ctx, s, r); err != nil {
			r.Outcome = "stack settings failed"
			return err
		}
		if err := p.uploadBundle(ctx, r, true); err != nil {
			r.Outcome = "source bundle upload failed"
			return err
		}
	}
	r.begin("apply")
	if r.Kind == "destroy" {
		p.say("\n  Approved by %s. Destroying…\n", rec.Approver)
	} else {
		p.say("\n  Approved by %s. Deploying…\n", rec.Approver)
	}
	p.step("terraform apply (approved by %s)", rec.Approver)
	log := p.openRunLog(filepath.Join(dir, "terraform.log"), os.O_APPEND|os.O_CREATE|os.O_WRONLY)
	defer log.Close()
	counter := newApplyCounter(r.Plan, func(t string) { p.progressNote("apply", t) })
	tlog := io.MultiWriter(log, &prefixWriter{w: p.Out}, counter)
	if r.Kind == "destroy" && p.realAWS() && s.Target.Cloud == "aws" {
		p.disableDeletionProtection(ctx)
	}
	err = p.applyPlan(ctx, planBin, tlog)
	if errors.Is(err, execx.ErrInterrupted) { // stopped safely by the engineer: keep or destroy
		return p.afterStop(ctx, s, r, rec)
	}
	if err != nil && r.Kind == "destroy" && p.realAWS() && s.Target.Cloud == "aws" {
		err = p.retryDestroy(ctx, dir, tlog, err)
	}
	if err != nil && r.Kind != "destroy" && p.realAWS() && s.Target.Cloud == "aws" {
		err = p.retryApply(ctx, dir, tlog, err)
	}
	if err != nil {
		r.end("apply", "failed", err.Error())
		r.Outcome = "apply failed"
		return err
	}
	r.end("apply", "ok", counter.summary(r.Kind == "destroy"))
	if r.Kind == "destroy" {
		p.StopForwards()
		if p.realAWS() && s.Target.Cloud == "aws" {
			p.deleteRegistries(ctx)
		}
		r.Outcome = "destroyed"
		return nil
	}
	if r.Phase == "platform" {
		r.Outcome = "cluster ready"
		return nil
	}
	if s.Target.Cloud == "aws" && build.ComposeHost(s) {
		if err := p.uploadBundle(ctx, r, false); err != nil { // first deploy: the bucket exists now
			r.Outcome = "source bundle upload failed"
			return err
		}
	}
	if s.Target.Cloud == "aws" && slices.Contains(s.RuntimesUsed(), "static") {
		if err := p.publishStaticSites(ctx, s, r); err != nil {
			r.Outcome = "static site upload failed"
			return err
		}
	}

	r.begin("verify")
	p.step("verify: services running and health checks")
	outs, err := p.tf(nil).Output(ctx)
	if err != nil {
		return err
	}
	if _, err := p.startForwards(s, outs); err != nil {
		fmt.Fprintf(p.Out, "    %v\n", err) // health checks then report the endpoint as unreachable
	}
	hc := p.healthChecker(s, outs, 6*time.Minute)
	p.refreshServiceConnect(ctx, s, r, hc.Cluster)
	p.waitStable(ctx, s, hc.Cluster)
	r.Health = hc.Run(ctx, s)
	// End to end: every public URL and every path its ingress proxies must reach the application.
	r.Health = append(r.Health, health.CheckRoutes(ctx, health.Routes(s, hc.Endpoints, p.TFDir()), nil)...)
	// Internal services (workers) have no URL: their logs must not show repeated connection failures.
	r.Health = append(r.Health, p.checkInternalLogs(ctx, s, hc.Cluster)...)
	ok := true
	for _, c := range r.Health {
		mark := "OK  "
		if c.Skipped {
			mark = "SKIP"
		}
		if !c.OK {
			mark, ok = "FAIL", false
		}
		fmt.Fprintf(p.Out, "    %s %-28s running %-5s %s %s\n", mark, c.Service, c.Running, c.URL, c.Detail)
	}
	healthy, total, endpoint := 0, 0, ""
	var bad []string
	for _, c := range r.Health {
		if c.Skipped {
			continue
		}
		total++
		if c.OK {
			healthy++
			if c.URL != "" && endpoint == "" {
				endpoint = c.URL
			}
		} else {
			bad = append(bad, c.Service)
		}
	}
	if !ok {
		r.end("verify", "failed", fmt.Sprintf("%d/%d healthy; unhealthy: %s", healthy, total, strings.Join(bad, ", ")))
		r.Outcome = "deployed with unhealthy services"
		p.say("  … diagnosing the unhealthy services with AI")
		if derr := p.Diagnose(ctx, s, r, hc.Cluster); derr != nil {
			fmt.Fprintf(p.Out, "    diagnosis failed: %v\n", derr)
		} else {
			p.say("  Diagnosis: %s", fileURL(filepath.Join(dir, "diagnosis.md")))
		}
		return errors.New("deployment applied but some services are unhealthy (see above and diagnosis.md)")
	}
	r.end("verify", "ok", fmt.Sprintf("%d/%d services healthy", healthy, total))
	r.Outcome = "deployed and healthy"
	_ = endpoint // shown in the result box (cmd/infra-pilot)
	return nil
}

// ---------------------------------------------------------------- entry points

// Prepare runs everything up to (not including) approval and returns the run.
func (p *P) Prepare(ctx context.Context, repo, env string, target spec.Target, redraft, regenerate, destroy bool) (*spec.Spec, *Run, error) {
	kind := "deploy"
	if destroy {
		kind = "destroy"
	}
	defer p.FlushPhases()
	// Redo only what a change requires (see changes.go).
	var ch *changes
	if !destroy {
		ch = p.detectChanges(ctx, repo)
		switch {
		case ch.first:
		case ch.profileChanged && !redraft:
			p.step("the application's structure changed (services, ports, datastores or settings): redrafting the spec")
			p.say("  • application structure changed: redrafting the spec and Terraform")
			if b := p.backupSpec(); b != "" {
				fmt.Fprintf(p.Out, "    your previous deploy.yaml is kept at %s\n", rel(p.Cfg.Root, b))
			}
			redraft, regenerate = true, true
		case ch.repoChanged:
			p.step("application code changed (structure unchanged): keeping spec and Terraform, rebuilding images")
			p.say("  • code changed: rebuilding images (spec and Terraform unchanged)")
		default:
			if s, r, ok := p.reusePlan(ch, redraft, regenerate); ok {
				return s, r, nil
			}
		}
	}
	specStart := time.Now()
	s, err := p.Spec(ctx, repo, env, target, redraft)
	if err != nil {
		p.stageLine(Stage{Name: "spec", Status: "failed", Detail: err.Error(), Duration: time.Since(specStart)})
		return nil, nil, err
	}
	specAction := "reused"
	if redraft {
		specAction = "drafted by AI"
	}
	p.stageLine(Stage{Name: "spec", Status: "ok", Detail: fmt.Sprintf("%s (%s)", rel(p.Cfg.Root, p.SpecPath()), specAction), Duration: time.Since(specStart)})
	if ch != nil && !ch.first && !redraft && ch.prev.SpecHash != "" && ch.prev.SpecHash != p.specHash() {
		p.step("deploy.yaml was edited since the last plan: regenerating Terraform")
		p.say("  • deploy.yaml edited: regenerating Terraform")
		regenerate = true
	}
	r, err := p.newRun(s.Environment, kind)
	if err != nil {
		return nil, nil, err
	}
	r.Repo = repo
	p.mem().runID = r.ID
	if !destroy {
		p.recordSpecEdits(ctx, s)
	}
	fail := func(stage string, err error) (*spec.Spec, *Run, error) {
		r.Outcome = stage + " failed: " + firstLine(err.Error())
		if !destroy {
			p.learnFromRun(ctx, s, r)
		}
		p.saveOrWarn(r)
		p.emitResult(r, err)
		return s, r, err
	}
	if s.Target.Cloud == "aws" { // before the concurrent build and generate stages read it
		if err := resolveAccount(ctx, p.Cfg); err != nil {
			return fail("init", err)
		}
	}
	if !destroy {
		// Repository files mounted into containers (spec `files`) must exist before validation.
		if err := build.WriteFiles(repo, p.TFDir(), s); err != nil {
			return fail("generate", err)
		}
		// Terraform generation (AI) and image builds (Docker) are independent: run them concurrently.
		var genErr, buildErr error
		var wg sync.WaitGroup
		wg.Add(2)
		go func() {
			defer wg.Done()
			r.begin("generate")
			if genErr = p.Generate(ctx, s, regenerate); genErr != nil {
				r.end("generate", "failed", genErr.Error())
				return
			}
			r.end("generate", "ok", "")
		}()
		go func() {
			defer wg.Done()
			r.begin("build")
			reusable := ch != nil && !ch.first && !ch.repoChanged && !regenerate && ch.prev.VarFile != "" && fileExists(ch.prev.VarFile) &&
				!build.ComposeHost(s) // the bundle also covers folders outside the repository: always rebuilt (content-addressed, uploaded once)
			if reusable && !p.imagesStillPushed(ctx, ch.prev.VarFile) {
				p.step("previous images are no longer in the registry: rebuilding")
				reusable = false
			}
			if reusable {
				p.step("repository unchanged: reusing the images built in run %s", ch.prev.PlanRun)
				if buildErr = copyFile(ch.prev.VarFile, filepath.Join(p.RunDir(r.ID), "images.tfvars.json"), 0o600); buildErr != nil {
					r.end("build", "failed", buildErr.Error())
					return
				}
				r.end("build", "skipped", "repository unchanged; images reused from run "+ch.prev.PlanRun)
				return
			}
			if buildErr = p.Build(ctx, s, repo, r); buildErr != nil {
				r.end("build", "failed", buildErr.Error())
				return
			}
			r.end("build", "ok", fmt.Sprintf("%d image(s), %d function package(s)", len(r.Images), len(r.Functions)))
		}()
		wg.Wait()
		if genErr != nil {
			return fail("generate", genErr)
		}
		if buildErr != nil {
			return fail("build", buildErr)
		}
	} else if err := p.writeBackend(s); err != nil {
		return fail("init", err)
	}
	if err := p.Plan(ctx, s, r, destroy); err != nil {
		return fail("plan", err)
	}
	if !destroy && r.Gates != nil && r.Gates.Blocked && p.maxRemediations() > 0 {
		p.say("  • checks blocked: the agent is fixing its own Terraform (up to %d attempts)", p.maxRemediations())
		if err := p.RemediateGates(ctx, s, r); err != nil {
			return fail("remediation", err)
		}
		for _, a := range r.Remediations {
			p.say("  • fix attempt %d: %s", a.N, a.Result)
		}
	}
	r.Outcome = "awaiting approval"
	if r.Gates != nil && r.Gates.Blocked {
		r.Outcome = "blocked"
	}
	if len(r.Remediations) > 0 || r.Outcome == "blocked" { // refresh the report with remediation attempts and final status
		if _, err := report.Write(p.RunDir(r.ID), p.ReportInput(r, s)); err != nil {
			fmt.Fprintf(p.Out, "    note: report not refreshed: %v\n", err)
		}
	}
	if !destroy {
		p.learnFromRun(ctx, s, r)
		if r.Outcome == "awaiting approval" && ch != nil && r.Phase == "" {
			p.saveState(State{RepoFingerprint: ch.repoFP, SpecHash: p.specHash(), TerraformHash: p.terraformHash(),
				VarFile: filepath.Join(p.RunDir(r.ID), "images.tfvars.json"), PlanRun: r.ID})
		}
	}
	return s, r, p.save(r)
}

// reusePlan returns the last reviewed plan when nothing changed since it was made.
func (p *P) reusePlan(ch *changes, redraft, regenerate bool) (*spec.Spec, *Run, bool) {
	if redraft || regenerate || ch.prev.PlanRun == "" || ch.prev.SpecHash != p.specHash() || ch.prev.TerraformHash != p.terraformHash() {
		return nil, nil, false
	}
	r, err := p.LoadRun(ch.prev.PlanRun)
	if err != nil || !Approvable(r) || r.Kind != "deploy" || !fileExists(filepath.Join(p.RunDir(r.ID), "plan.bin")) {
		return nil, nil, false
	}
	s, err := spec.Load(p.SpecPath())
	if err != nil || s.Validate() != nil {
		return nil, nil, false
	}
	p.step("nothing changed since run %s: reusing its reviewed plan (no rebuild, no re-plan)", r.ID)
	p.say("  • nothing changed since run %s: reusing its reviewed plan", r.ID)
	return s, r, true
}

// Finish runs approval + apply + verify for a prepared run.
func (p *P) Finish(ctx context.Context, s *spec.Spec, r *Run, in *os.File) error {
	err := p.Apply(ctx, s, r, in)
	p.FlushPhases()
	if r.Kind != "destroy" {
		p.recordApply(ctx, s, r, err)
		p.learnFromRun(ctx, s, r)
	}
	if serr := p.save(r); serr != nil && err == nil {
		err = serr
	}
	p.emitResult(r, err)
	return err
}

// previousImages finds the image var file of the most recent run that built images.
func (p *P) previousImages(exclude string) string {
	entries, _ := os.ReadDir(p.RunsDir())
	for i := len(entries) - 1; i >= 0; i-- {
		e := entries[i]
		if e.IsDir() && e.Name() != exclude {
			if f := filepath.Join(p.RunsDir(), e.Name(), "images.tfvars.json"); fileExists(f) {
				return f
			}
		}
	}
	return ""
}

// ---------------------------------------------------------------- helpers

func fileExists(p string) bool { _, err := os.Stat(p); return err == nil }

func rel(root, p string) string {
	if r, err := filepath.Rel(root, p); err == nil {
		return r
	}
	return p
}

// firstLine returns the summary line of a message. When the first line only introduces a list
// ("…:" followed by "  - item" lines), the items are kept on the same line, joined by "; ", so a
// run summary never shows a bare "spec is invalid:" with the reasons hidden.
func firstLine(s string) string {
	l, rest, ok := strings.Cut(s, "\n")
	if !ok || !strings.HasSuffix(strings.TrimSpace(l), ":") {
		return l
	}
	var items []string
	for _, x := range strings.Split(rest, "\n") {
		if x = strings.TrimSpace(x); strings.HasPrefix(x, "- ") {
			items = append(items, strings.TrimPrefix(x, "- "))
		} else if x != "" {
			break
		}
	}
	if len(items) == 0 {
		return l
	}
	return strings.TrimSpace(l) + " " + strings.Join(items, "; ")
}

func indent(s string) string {
	return strings.ReplaceAll(strings.TrimRight(s, "\n"), "\n", "\n    ") + "\n"
}

type prefixWriter struct {
	w   io.Writer
	buf []byte
}

// Write forwards only Terraform's progress lines (resource creation/completion) to keep output short.
func (pw *prefixWriter) Write(b []byte) (int, error) {
	pw.buf = append(pw.buf, b...)
	for {
		i := strings.IndexByte(string(pw.buf), '\n')
		if i < 0 {
			break
		}
		line := string(pw.buf[:i])
		pw.buf = pw.buf[i+1:]
		if strings.Contains(line, "Creation complete") || strings.Contains(line, "Destruction complete") ||
			strings.Contains(line, "Apply complete") || strings.Contains(line, "Error") {
			fmt.Fprintf(pw.w, "    %s\n", strings.TrimSpace(line))
		}
	}
	return len(b), nil
}

// healthChecker builds the per-runtime health checker from the root outputs contract:
// `endpoints` (service => URL or host:port), `cluster_name` and `kubeconfig`.
func (p *P) healthChecker(s *spec.Spec, outs map[string]json.RawMessage, wait time.Duration) *health.Checker {
	var cluster, kubeconfig string
	_ = json.Unmarshal(outs["cluster_name"], &cluster)
	_ = json.Unmarshal(outs["kubeconfig"], &kubeconfig)
	if cluster == "" {
		cluster = p.App
	}
	endpoints := map[string]string{}
	var raw map[string]any
	if json.Unmarshal(outs["endpoints"], &raw) == nil {
		for k, v := range raw {
			if str, ok := v.(string); ok && str != "" {
				endpoints[k] = str
			}
		}
	}
	region := p.Cfg.Targets.AWS.Region
	emulator := p.Cfg.Targets.AWS.Emulator
	if s.Target.Cloud == "gcp" {
		region, emulator = p.Cfg.Targets.GCP.Region, p.Cfg.Targets.GCP.Emulator
	}
	return &health.Checker{Cluster: cluster, Env: p.ExecEnv(), Region: region, Wait: wait,
		Cloud: s.Target.Cloud, Emulator: emulator, Endpoints: endpoints, Kubeconfig: kubeconfig}
}

func publicServices(s *spec.Spec) []string {
	var out []string
	for _, sv := range s.Services {
		if sv.Public {
			out = append(out, sv.Name)
		}
	}
	return out
}

func cdnOriginBuckets(s *spec.Spec) []string {
	var out []string
	for _, r := range s.Resources {
		if b, ok := strings.CutPrefix(r.Origin, "bucket:"); ok && r.Kind == "cdn" {
			out = append(out, b)
		}
	}
	return out
}

// Approvable reports whether a run's plan was never applied and can still be approved:
// it is waiting for approval, or the engineer declined it earlier.
func Approvable(r *Run) bool {
	return r.Outcome == "awaiting approval" || strings.HasPrefix(r.Outcome, "not approved")
}

// clusterModule returns the label of the Kubernetes cluster module in the generated main.tf, if any.
func (p *P) clusterModule() string {
	b, err := os.ReadFile(filepath.Join(p.TFDir(), "main.tf"))
	if err != nil {
		return ""
	}
	if m := clusterModuleRx.FindSubmatch(b); m != nil {
		return string(m[1])
	}
	return ""
}

var clusterModuleRx = regexp.MustCompile(`module\s+"([A-Za-z0-9_-]+)"\s*\{[^}]*?source\s*=\s*"[^"]*/(?:eks|gke)-cluster"`)

func hasModule(addrs []string, label string) bool {
	for _, a := range addrs {
		if strings.HasPrefix(a, "module."+label+".") {
			return true
		}
	}
	return false
}

// waitStable waits until every ECS service of a real-AWS deployment has finished its rollout:
// old tasks keep serving for minutes after an apply and give false results (lesson P27).
func (p *P) waitStable(ctx context.Context, s *spec.Spec, cluster string) {
	if s.Target.Cloud != "aws" || p.Cfg.Targets.AWS.Emulator || cluster == "" {
		return
	}
	var names []string
	for _, sv := range s.Services {
		if s.EffectiveRuntime(sv) == "serverless-container" {
			names = append(names, sv.Name)
		}
	}
	for i := 0; i < len(names); i += 10 { // the waiter accepts at most 10 services
		batch := names[i:min(i+10, len(names))]
		args := append([]string{"ecs", "wait", "services-stable", "--cluster", cluster, "--region", p.Cfg.Targets.AWS.Region, "--services"}, batch...)
		if _, err := execx.Run(ctx, execx.Cmd{Name: "aws", Args: args, Env: p.awsEnv(), Timeout: 12 * time.Minute}); err != nil {
			fmt.Fprintf(p.Out, "    rollout not stable yet (%s); checking anyway\n", firstLine(err.Error()))
		}
	}
}

// refreshServiceConnect restarts the app services once after an apply that created ECS services.
// A Service Connect client learns only the names of services that existed when its task started;
// Terraform creates all services in parallel, so a worker could start before "db" was registered
// and retry forever ("Waiting for db") while other services worked (2026-12-04).
func (p *P) refreshServiceConnect(ctx context.Context, s *spec.Spec, r *Run, cluster string) {
	if s.Target.Cloud != "aws" || p.Cfg.Targets.AWS.Emulator || cluster == "" || r.Plan == nil {
		return
	}
	created := false
	for _, c := range r.Plan.Changes {
		if c.Type == "aws_ecs_service" && slices.Contains(c.Actions, "create") {
			created = true
			break
		}
	}
	if !created || !p.usesServiceConnect() {
		return
	}
	p.step("service connect: restarting app services so every task sees all service names")
	for _, sv := range s.Services {
		if s.EffectiveRuntime(sv) != "serverless-container" {
			continue
		}
		if _, err := execx.Run(ctx, execx.Cmd{Name: "aws", Env: p.awsEnv(), Timeout: time.Minute, Args: []string{
			"ecs", "update-service", "--cluster", cluster, "--service", sv.Name, "--force-new-deployment",
			"--region", p.Cfg.Targets.AWS.Region, "--query", "service.serviceName", "--output", "text"}}); err != nil {
			fmt.Fprintf(p.Out, "    could not restart %s: %s\n", sv.Name, firstLine(err.Error()))
		}
	}
}

// usesServiceConnect reports whether the generated Terraform enables ECS Service Connect.
func (p *P) usesServiceConnect() bool {
	b, err := os.ReadFile(filepath.Join(p.TFDir(), "main.tf"))
	return err == nil && strings.Contains(string(b), "service_connect_namespace")
}

// internalFailureRx matches log lines of a service that cannot reach a dependency.
var internalFailureRx = regexp.MustCompile(`(?i)waiting for (db|database|redis|postgres|mysql|mongo|kafka|rabbit|queue|broker)|connection refused|econnrefused|could not connect|cannot connect|failed to connect|unable to connect|no such host|name or service not known|nodename nor servname|unknown host|could not translate host name|connection timed out|getaddrinfo`)

// checkInternalLogs flags non-public ECS services whose recent logs keep failing to reach a
// dependency. Health checks and route probes only cover public services, so a worker that never
// reached its database once passed verify as healthy (lesson P40).
func (p *P) checkInternalLogs(ctx context.Context, s *spec.Spec, cluster string) []health.Check {
	if s.Target.Cloud != "aws" || p.Cfg.Targets.AWS.Emulator || cluster == "" {
		return nil
	}
	var out []health.Check
	since := time.Now().Add(-2 * time.Minute).UnixMilli()
	for _, sv := range s.Services {
		if sv.Public || s.EffectiveRuntime(sv) != "serverless-container" {
			continue
		}
		var res struct {
			Events []struct{ Message string } `json:"events"`
		}
		err := p.awsCLI(ctx, &res, "logs", "filter-log-events", "--log-group-name", "/ecs/"+cluster+"/"+sv.Name,
			"--start-time", fmt.Sprint(since), "--max-items", "200")
		c := health.Check{Service: sv.Name, Runtime: "logs", Running: "-"}
		if err != nil {
			c.OK, c.Skipped, c.Detail = true, true, "logs not readable: "+firstLine(err.Error())
			out = append(out, c)
			continue
		}
		fails, last := 0, ""
		for _, e := range res.Events {
			if internalFailureRx.MatchString(e.Message) {
				fails++
				last = strings.TrimSpace(e.Message)
			}
		}
		if fails >= 5 {
			c.Detail = fmt.Sprintf("%d connection failures in its logs in the last 2 minutes, e.g. %q", fails, shortLine(last, 120))
		} else {
			c.OK, c.Detail = true, "no repeated connection failures in recent logs"
		}
		out = append(out, c)
	}
	return out
}

// moduleRx matches a module block's label and source in the generated main.tf.
var moduleRx = regexp.MustCompile(`module\s+"([A-Za-z0-9_-]+)"\s*\{[^}]*?source\s*=\s*"([^"]+)"`)

// platformTargets lists what stage 1 of a first Kubernetes deploy creates: every module except the
// Kubernetes workloads (which need the cluster's API). Targeting only the cluster module created
// just its direct dependencies: the subnets without the NAT gateway and route tables, so the nodes
// could not reach AWS APIs and never joined (2026-12-03).
func (p *P) platformTargets(cluster string) []string {
	b, err := os.ReadFile(filepath.Join(p.TFDir(), "main.tf"))
	if err != nil {
		return []string{"module." + cluster}
	}
	var out []string
	for _, m := range moduleRx.FindAllSubmatch(b, -1) {
		label, src := string(m[1]), string(m[2])
		if strings.HasSuffix(src, "-workload") || strings.HasSuffix(src, "-storage") {
			continue
		}
		out = append(out, "module."+label)
	}
	if len(out) == 0 {
		return []string{"module." + cluster}
	}
	return out
}

// shortLine cuts s to at most n runes for one-line messages.
func shortLine(s string, n int) string {
	r := []rune(s)
	if len(r) <= n {
		return s
	}
	return string(r[:n-1]) + "…"
}
