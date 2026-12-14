// Package eval measures infra-pilot end to end on a fixed set of public test repositories
// without deploying anything: scan -> AI target choice -> AI spec -> AI Terraform (guard,
// validate, repair) -> static gates, and with plan mode also terraform plan, all gates and
// the AI risk review. Each case is scored against human-written expected facts
// (evals/cases/*.yaml); results are kept as JSON and Markdown so runs can be compared.
package eval

import (
	"archive/zip"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"sync"
	"time"

	"infra-pilot/internal/build"
	"infra-pilot/internal/config"
	"infra-pilot/internal/gates"
	"infra-pilot/internal/generate"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/prompts"
	"infra-pilot/internal/report"
	"infra-pilot/internal/scan"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/target"
	"infra-pilot/internal/tf"
)

// Modes.
const (
	ModeOffline = "offline" // no cloud, no emulator, no Docker: generate + validate + tflint/gitleaks
	ModePlan    = "plan"    // also terraform plan against the configured target, all gates, AI review
)

// AppPrefix keeps eval deployments apart from real ones.
const AppPrefix = "eval-"

// Runner executes cases in a scratch workspace that never touches deployments/ or .infra-pilot/.
type Runner struct {
	Cfg     *config.Config // loaded configuration (its Root is the project root)
	Mode    string
	WorkDir string    // scratch workspace, e.g. <root>/evals/.work
	Out     io.Writer // progress
	// Provider overrides the configured AI provider (nil: llm.New(Cfg.LLM)).
	Provider llm.Provider
	// Repeats runs the whole suite k times (default 1) to measure run-to-run variation.
	Repeats int
}

// Run evaluates every case in order and returns the full report.
func (rn *Runner) Run(ctx context.Context, cases []Case, version string) (*Report, error) {
	if rn.Mode != ModeOffline && rn.Mode != ModePlan {
		return nil, fmt.Errorf("unknown mode %q (offline | plan)", rn.Mode)
	}
	cfg, err := rn.workspace()
	if err != nil {
		return nil, err
	}
	base := rn.Provider
	if base == nil {
		if base, err = llm.New(rn.Cfg.LLM); err != nil {
			return nil, err
		}
	}
	if target.Facts == nil {
		target.Facts = generate.TargetFacts
	}
	k := max(rn.Repeats, 1)
	rep := &Report{Version: version, Started: time.Now().UTC(), Mode: rn.Mode, Provider: base.Name(), Model: rn.Cfg.LLM.Model,
		Effort: rn.Cfg.LLM.Effort, Repeats: k}
	// Attempt-major order: a slow or rate-limited period then hits every case, not one case k times.
	for attempt := 1; attempt <= k && ctx.Err() == nil; attempt++ {
		for _, c := range cases {
			label := c.Name
			if k > 1 {
				label = fmt.Sprintf("%s [%d/%d]", c.Name, attempt, k)
			}
			fmt.Fprintf(rn.Out, "==> %s (%s, %s)\n", label, rn.Mode, orDefault(c.Category, CategoryFunctional))
			r := rn.runCase(ctx, cfg, base, c)
			if k > 1 {
				r.Attempt = attempt
			}
			Judge(c, &r)
			status := "PASS"
			if !r.Passed {
				status = "FAIL: " + strings.Join(r.Failures, "; ")
			}
			fmt.Fprintf(rn.Out, "    %s:%s · %d AI call(s) · %s · %s\n", r.Target.Cloud, r.Target.Runtime, r.AI.Calls, r.Wall.Round(time.Second), status)
			rep.Cases = append(rep.Cases, r)
			if ctx.Err() != nil {
				break
			}
		}
	}
	rep.Aggregate = Summarise(rep.Cases)
	if k > 1 {
		rep.Reliability = Reliable(rep.Cases, k)
	}
	return rep, nil
}

// workspace prepares <WorkDir>/root: a project root whose module library, policies and
// gitleaks config are links to the real ones, so generated code resolves library paths
// exactly as in a real deployment while deployments/, state and caches stay in the scratch area.
func (rn *Runner) workspace() (*config.Config, error) {
	root := filepath.Join(rn.WorkDir, "root")
	if err := os.MkdirAll(filepath.Join(root, "deployments"), 0o700); err != nil {
		return nil, err
	}
	for _, n := range []string{"modules", "policies", ".gitleaks.toml"} {
		src := filepath.Join(rn.Cfg.Root, n)
		if _, err := os.Stat(src); err != nil {
			continue
		}
		dst := filepath.Join(root, n)
		_ = os.Remove(dst)
		if err := os.Symlink(src, dst); err != nil {
			return nil, err
		}
	}
	cfg := *rn.Cfg
	cfg.Root = root
	if rn.Mode == ModeOffline { // these read the plan JSON, which needs a reachable target
		cfg.Gates.Checkov, cfg.Gates.Trivy, cfg.Gates.Conftest, cfg.Gates.Infracost = false, false, false, "off"
	}
	return &cfg, nil
}

func (rn *Runner) runCase(ctx context.Context, cfg *config.Config, base llm.Provider, c Case) (r Result) {
	r = Result{Case: c.Name, Repo: c.Repo, Mode: rn.Mode}
	rec := &recorder{p: base}
	start := time.Now()
	defer func() { r.Wall = time.Since(start); r.AI = rec.total() }()
	stage := func(name string, f func() error) error {
		rec.setStage(name)
		t := time.Now()
		err := f()
		st := StageResult{Name: name, Status: "ok", Duration: time.Since(t), AI: rec.stageUsage(name)}
		if err != nil {
			st.Status = "failed"
			r.Error = name + ": " + err.Error()
		}
		r.Stages = append(r.Stages, st)
		return err
	}
	app := AppPrefix + c.Name
	repo := c.RepoPath(rn.Cfg.Root)
	deployDir := filepath.Join(cfg.Root, "deployments", app)
	_ = os.RemoveAll(deployDir) // every run starts clean: no reused spec or Terraform
	tfDir := filepath.Join(deployDir, "terraform")

	var prof *scan.Profile
	if stage("scan", func() (err error) {
		if prof, err = scan.Scan(repo); err != nil {
			return err
		}
		return scan.CheckDeployable(repo, prof)
	}) != nil {
		return r
	}
	var d *target.Decision
	if stage("target", func() (err error) { d, err = target.Choose(ctx, rec, cfg, prof); return err }) != nil {
		return r
	}
	r.Target = TargetResult{Cloud: d.Cloud, Runtime: d.Runtime, Reason: d.Reason, Adjusted: d.Adjusted}
	if prof.CurrentPlatform != nil {
		r.Target.CurrentPlatform = prof.CurrentPlatform.Kind
	}
	_ = target.SaveDecision(deployDir, d)

	region := cfg.Targets.AWS.Region
	if d.Cloud == "gcp" {
		region = cfg.Targets.GCP.Region
	}
	var s *spec.Spec
	err := stage("spec", func() (err error) {
		s, _, err = generate.DraftSpec(ctx, rec, cfg, prof, app, "dev", spec.Target{Cloud: d.Cloud, Runtime: d.Runtime, Region: region})
		return err
	})
	if err != nil {
		r.Spec = SpecResult{Error: err.Error(), AICalls: rec.stageUsage("spec").Calls}
		return r
	}
	r.Spec = observeSpec(s)
	r.Spec.AICalls = rec.stageUsage("spec").Calls
	_ = s.Save(filepath.Join(deployDir, "deploy.yaml"))

	run := &tf.Runner{Bin: cfg.IaC.Binary, Dir: tfDir, Env: target.ExecEnv(cfg), Timeout: cfg.IaC.Timeout, Log: io.Discard}
	initArgs := []string{filepath.Join(tfDir, "backend.hcl")}
	err = stage("generate", func() error {
		if err := localBackend(cfg, s, tfDir); err != nil {
			return err
		}
		// Mounted config files go to terraform/files/<service>/ exactly as a real deployment does
		// (pipeline: build.WriteFiles); without them file("${path.module}/files/...") fails to validate.
		if err := build.WriteFiles(repo, tfDir, s); err != nil {
			return err
		}
		notes, _, err := generate.Terraform(ctx, rec, cfg, s, tfDir, run, initArgs)
		for _, n := range notes {
			if strings.HasPrefix(n, "Tier ") {
				r.Terraform.Tiers = append(r.Terraform.Tiers, n)
			}
		}
		return err
	})
	r.Terraform.ForbiddenMatches = forbiddenTerraform(tfDir, c.ForbiddenTerraform)
	r.Terraform.RepairRounds, r.Terraform.GroundingRounds, r.Terraform.Problems = rec.repairs, rec.grounding, rec.problems
	r.Terraform.GuardViolations, r.Terraform.ValidateErrors = ClassifyProblems(rec.problems)
	if err != nil {
		r.Terraform.Error = err.Error()
		return r
	}
	r.Terraform.Valid = true
	r.Terraform.ValidFirstTry = rec.repairs == 0

	// Gates and plan get the same inputs a real run uses (lesson P12): no images are built
	// here, so placeholder image references and function packages stand in for them.
	varFile, err := placeholderVars(s, deployDir)
	if err != nil {
		r.Error = "vars: " + err.Error()
		return r
	}
	in := gates.Inputs{TFDir: tfDir, Env: s.Environment, ExecEnv: target.ExecEnv(cfg), Cloud: s.Target.Cloud, VarFiles: []string{varFile},
		PublicServices: publicServices(s), CDNOriginBuckets: cdnOriginBuckets(s)}
	var sum *tf.Summary
	if rn.Mode == ModePlan {
		in.RepoDir = repo
		r.Plan = &PlanResult{}
		perr := stage("plan", func() error {
			planBin := filepath.Join(deployDir, "plan.bin")
			if err := run.Plan(ctx, planBin, false, varFile); err != nil {
				return err
			}
			pj, err := run.ShowJSON(ctx, planBin)
			if err != nil {
				return err
			}
			in.PlanJSON = filepath.Join(deployDir, "plan.json")
			if err := os.WriteFile(in.PlanJSON, pj, 0o600); err != nil {
				return err
			}
			sum, err = tf.Summarise(pj)
			return err
		})
		if perr != nil {
			r.Plan.Error = perr.Error()
			return r
		}
		r.Plan.OK, r.Plan.Create = true, sum.Create
	}
	var g *gates.Report
	_ = stage("gates", func() error { g = gates.Run(ctx, cfg, in); return nil })
	r.Gates = observeGates(g)
	if rn.Mode == ModePlan {
		_ = stage("review", func() error {
			rev, _, err := report.RunReview(ctx, rec, s, sum, g)
			if err != nil {
				return err
			}
			r.Review = &ReviewResult{Recommendation: rev.Recommendation, Risk: rev.RiskLevel, Concerns: len(rev.Concerns)}
			return nil
		})
	}
	return r
}

// forbiddenTerraform returns "file: pattern" for every forbidden pattern found in the
// generated *.tf files (the eval's own backend override excluded).
func forbiddenTerraform(tfDir string, patterns []string) []string {
	if len(patterns) == 0 {
		return nil
	}
	files, _ := filepath.Glob(filepath.Join(tfDir, "*.tf"))
	var out []string
	for _, f := range files {
		if filepath.Base(f) == "eval_override.tf" {
			continue
		}
		b, err := os.ReadFile(f) // #nosec G304 -- eval case file listed from evals/
		if err != nil {
			continue
		}
		for _, p := range patterns {
			if regexp.MustCompile(p).Match(b) { // compiled once at load (Case.check)
				out = append(out, filepath.Base(f)+": "+p)
			}
		}
	}
	return out
}

// localBackend writes providers.tf and backend.hcl as a real deployment does, then overrides
// the remote backend with a local one (an *_override.tf file), so init and validate need no
// state bucket and the eval can never touch real state.
func localBackend(cfg *config.Config, s *spec.Spec, tfDir string) error {
	t, err := target.For(cfg, s.Target.Cloud)
	if err != nil {
		return err
	}
	if err := target.WriteFiles(t, s, tfDir); err != nil {
		return err
	}
	if err := os.WriteFile(filepath.Join(tfDir, "eval_override.tf"), []byte("# infra-pilot eval: local state only.\nterraform {\n  backend \"local\" {}\n}\n"), 0o600); err != nil {
		return err
	}
	return os.WriteFile(filepath.Join(tfDir, "backend.hcl"), []byte("path = \"terraform.tfstate\"\n"), 0o600)
}

// placeholderVars writes images (and function packages) as a real build would, with
// placeholder references: <deployDir>/images.tfvars.json.
func placeholderVars(s *spec.Spec, deployDir string) (string, error) {
	var imgs []build.Image
	var pkgs []build.FunctionPackage
	for _, sv := range s.Services {
		switch {
		case sv.Function != nil || s.EffectiveRuntime(sv) == "function":
			zp := filepath.Join(deployDir, "functions", sv.Name+".zip")
			if err := emptyZip(zp); err != nil {
				return "", err
			}
			pkgs = append(pkgs, build.FunctionPackage{Service: sv.Name, Path: zp})
		case sv.Build != nil:
			imgs = append(imgs, build.Image{Service: sv.Name, Ref: "registry.invalid/" + s.App + "/" + sv.Name + ":eval"})
		}
	}
	vf := filepath.Join(deployDir, "images.tfvars.json")
	return vf, build.WriteVars(vf, imgs, pkgs)
}

func emptyZip(path string) error {
	if err := os.MkdirAll(filepath.Dir(path), 0o700); err != nil {
		return err
	}
	f, err := os.Create(path) // #nosec G304 -- path inside the eval scratch workspace
	if err != nil {
		return err
	}
	zw := zip.NewWriter(f)
	w, err := zw.Create("handler.py")
	if err == nil {
		_, err = w.Write([]byte("# infra-pilot eval placeholder\n"))
	}
	if cerr := zw.Close(); err == nil {
		err = cerr
	}
	if cerr := f.Close(); err == nil {
		err = cerr
	}
	return err
}

func observeSpec(s *spec.Spec) SpecResult {
	o := SpecResult{Valid: true}
	for _, sv := range s.Services {
		// An HTTP-triggered function is reachable through its API like a public service.
		public := sv.Public || (sv.Function != nil && sv.Function.Trigger == "http")
		o.Services = append(o.Services, ObservedService{Name: sv.Name, Public: public})
	}
	for _, d := range s.Datastores {
		o.Datastores = append(o.Datastores, d.Engine)
	}
	for _, x := range s.Resources {
		o.Resources = append(o.Resources, x.Kind)
	}
	return o
}

func observeGates(g *gates.Report) GatesResult {
	o := GatesResult{Ran: true}
	o.Blocking, o.Accepted, o.Advisory = g.Counts()
	per := map[string]int{}
	for _, f := range g.Findings {
		if f.Blocking {
			per[f.Tool]++
			o.BlockingIDs = append(o.BlockingIDs, f.Tool+":"+f.ID)
		}
	}
	for _, t := range g.Tools {
		o.Tools = append(o.Tools, ToolStatus{Tool: t.Tool, Status: t.Status, Findings: t.Findings, Blocking: per[t.Tool]})
		if t.Tool == "conftest" && t.Status != "skipped" {
			pass := per["conftest"] == 0 && t.Status != "error"
			o.PolicyPass = &pass
		}
	}
	return o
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
	for _, x := range s.Resources {
		if b, ok := strings.CutPrefix(x.Origin, "bucket:"); x.Kind == "cdn" && ok {
			out = append(out, b)
		}
	}
	return out
}

// ---------------------------------------------------------------- AI call recorder

// recorder wraps the AI provider: it attributes every call to the current stage and
// recognises the Terraform repair loop (repair prompt) and grounding rounds (needs only).
type recorder struct {
	p         llm.Provider
	mu        sync.Mutex
	stage     string
	calls     []call
	repairs   int
	grounding int
	problems  []string
}

type call struct {
	stage string
	resp  *llm.Response
}

func (rc *recorder) Name() string { return rc.p.Name() }

func (rc *recorder) setStage(s string) { rc.mu.Lock(); rc.stage = s; rc.mu.Unlock() }

func (rc *recorder) Complete(ctx context.Context, req llm.Request) (*llm.Response, error) {
	resp, err := rc.p.Complete(ctx, req)
	rc.mu.Lock()
	defer rc.mu.Unlock()
	if strings.HasPrefix(req.System, prompts.Repair) {
		rc.repairs++
		rc.problems = append(rc.problems, errorsToFix(req.Prompt)...)
	}
	if resp != nil {
		rc.calls = append(rc.calls, call{rc.stage, resp})
		if rc.stage == "generate" && err == nil {
			var g struct {
				MainTF string            `json:"main_tf"`
				Needs  []json.RawMessage `json:"needs"`
			}
			if json.Unmarshal(resp.JSON, &g) == nil && strings.TrimSpace(g.MainTF) == "" && len(g.Needs) > 0 {
				rc.grounding++
			}
		}
	}
	return resp, err
}

// errorsToFix extracts the problem list from a repair prompt.
func errorsToFix(prompt string) []string {
	_, after, ok := strings.Cut(prompt, "## Errors to fix\n")
	if !ok {
		return nil
	}
	var out []string
	for _, l := range strings.Split(after, "\n- ") {
		if l = strings.TrimSpace(strings.TrimPrefix(l, "- ")); l != "" {
			out = append(out, l)
		}
	}
	return out
}

func (rc *recorder) stageUsage(stage string) AIUsage {
	rc.mu.Lock()
	defer rc.mu.Unlock()
	var u AIUsage
	for _, c := range rc.calls {
		if c.stage == stage {
			u.add(c.resp)
		}
	}
	return u
}

func (rc *recorder) total() AIUsage {
	rc.mu.Lock()
	defer rc.mu.Unlock()
	var u AIUsage
	for _, c := range rc.calls {
		u.add(c.resp)
	}
	return u
}

func (u *AIUsage) add(r *llm.Response) {
	u.Calls++
	u.InputTokens += r.InputTokens
	u.OutputTokens += r.OutputTokens
	u.CostUSD += r.CostUSD
}
