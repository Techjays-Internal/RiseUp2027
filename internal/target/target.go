// Package target holds everything that differs between clouds: the deterministic
// providers.tf and backend files, state bootstrap, the environment for Terraform and
// CLIs, and the capability facts given to the AI. The AI never writes these files.
// It also describes the Terraform module library to the AI from the modules' own
// variables.tf and outputs.tf, so the description can never drift.
package target

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"slices"
	"sort"
	"strings"
	"time"

	"github.com/hashicorp/hcl/v2/hclwrite"

	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/prompts"
	"infra-pilot/internal/scan"
	"infra-pilot/internal/spec"
)

// Target is one cloud.
type Target interface {
	// ProvidersTF returns the deterministic providers.tf for the spec.
	ProvidersTF(s *spec.Spec) string
	// BackendHCL returns the backend configuration passed to `terraform init -backend-config`.
	BackendHCL(s *spec.Spec) string
	// EnsureState creates the remote state bucket if it does not exist.
	EnsureState(ctx context.Context, log func(string, ...any)) error
	// Facts describes what the target can run, for the AI spec prompt.
	Facts() string
}

// For returns the target for a cloud.
func For(c *config.Config, cloud string) (Target, error) {
	switch cloud {
	case "aws":
		return &AWS{c: c}, nil
	case "gcp":
		return &GCP{c: c}, nil
	}
	return nil, fmt.Errorf("unknown cloud %q (aws or gcp)", cloud)
}

// Supported lists every cloud:runtime pair infra-pilot accepts.
var Supported = []string{
	"aws:serverless-container", "aws:vm", "aws:kubernetes", "aws:function",
	"aws:compose-host", "aws:static",
	"gcp:serverless-container", "gcp:vm", "gcp:kubernetes", "gcp:function", "gcp:static",
}

// PlatformRuntime returns the runtime on cloud that is equivalent to where the application runs
// today (scan.CurrentPlatform.Kind), or "" when the cloud has no equivalent. Moving an app to
// another platform only to fit the module library is never the goal.
func PlatformRuntime(cloud, kind string) string {
	switch kind {
	case scan.PlatformStatic:
		return "static"
	case scan.PlatformServerless, scan.PlatformSAM:
		if cloud == "aws" || kind == scan.PlatformServerless {
			return "function"
		}
	case scan.PlatformKubernetes:
		return "kubernetes"
	case scan.PlatformComposeServer:
		if cloud == "aws" {
			return "compose-host"
		}
		return "vm"
	case scan.PlatformVercel, scan.PlatformNetlify, scan.PlatformFly, scan.PlatformAppEngine, scan.PlatformHeroku:
		// A managed web app. On AWS: ECS Fargate (ARM64) behind a load balancer and CloudFront.
		// App Runner is closed to new customers, Amplify Hosting needs a Git connection, and
		// Lambda (OpenNext) is risky for long streaming routes. On GCP: Cloud Run.
		return "serverless-container"
	}
	return ""
}

// Validate checks a cloud:runtime pair.
func Validate(cloud, runtime string) error {
	if !slices.Contains(Supported, cloud+":"+runtime) {
		return fmt.Errorf("target %s:%s is not supported (supported: %s)", cloud, runtime, strings.Join(Supported, ", "))
	}
	return nil
}

// ExecEnv returns environment variables for Terraform, cloud CLIs and scanners. Variables
// for both clouds are set: each provider ignores the other's, so one environment serves
// multi-cloud runs.
func ExecEnv(c *config.Config) []string {
	a := c.Targets.AWS
	// TF_VAR_region feeds variable "region" in the generated providers.tf (no region is committed).
	// pipeline.P.ExecEnv overrides it with the deployment's deploy.yaml target.region when set.
	env := []string{"AWS_REGION=" + a.Region, "AWS_DEFAULT_REGION=" + a.Region, "TF_VAR_region=" + a.Region}
	if a.Emulator {
		env = append(env, "AWS_ENDPOINT_URL="+a.Endpoint, "AWS_ACCESS_KEY_ID=test", "AWS_SECRET_ACCESS_KEY=test")
	} else {
		if a.Profile != "" {
			env = append(env, "AWS_PROFILE="+a.Profile)
		}
		if a.AccountID != "" { // account guard in providers.tf (allowed_account_ids)
			env = append(env, "TF_VAR_aws_account_id="+a.AccountID)
		}
	}
	g := c.Targets.GCP
	env = append(env, "GOOGLE_PROJECT="+g.Project, "GOOGLE_REGION="+g.Region, "CLOUDSDK_CORE_PROJECT="+g.Project)
	if g.Emulator {
		// floci-gcp ignores authentication; the provider still needs a token to start.
		env = append(env, "GOOGLE_OAUTH_ACCESS_TOKEN=fake", "STORAGE_EMULATOR_HOST="+g.Endpoint,
			"CLOUDSDK_API_ENDPOINT_OVERRIDES_RUN="+strings.TrimRight(g.Endpoint, "/")+"/")
	}
	return env
}

// BackendArgs returns backend settings that are passed to `terraform init -backend-config=<k=v>`
// at run time instead of being written to backend.hcl (for example the AWS state bucket, whose
// name contains the account ID). Targets without such settings return nil.
func BackendArgs(t Target) ([]string, error) {
	if x, ok := t.(interface{ BackendArgs() ([]string, error) }); ok {
		return x.BackendArgs()
	}
	return nil, nil
}

// WriteFiles writes providers.tf and backend.hcl into tfDir.
func WriteFiles(t Target, s *spec.Spec, tfDir string) error {
	if err := os.MkdirAll(tfDir, 0o755); err != nil { // #nosec G301 -- repository source file (Terraform/YAML/docs) meant to be reviewed and committed; holds no secret values (gitleaks gate)
		return err
	}
	// hclwrite.Format applies terraform fmt's layout, so infra-pilot's own file never fails the fmt check.
	if err := os.WriteFile(filepath.Join(tfDir, "providers.tf"), hclwrite.Format([]byte(t.ProvidersTF(s))), 0o644); err != nil { // #nosec G306 -- repository source file (Terraform/YAML/docs) meant to be reviewed and committed; holds no secret values (gitleaks gate)
		return err
	}
	if x, ok := t.(interface {
		ExtraFiles(*spec.Spec) map[string]string
	}); ok {
		for name, body := range x.ExtraFiles(s) {
			if err := os.WriteFile(filepath.Join(tfDir, name), hclwrite.Format([]byte(body)), 0o644); err != nil { // #nosec G306 -- repository source file (Terraform/YAML/docs) meant to be reviewed and committed; holds no secret values (gitleaks gate)
				return err
			}
		}
	}
	return os.WriteFile(filepath.Join(tfDir, "backend.hcl"), []byte(t.BackendHCL(s)), 0o644) // #nosec G306 -- repository source file (Terraform/YAML/docs) meant to be reviewed and committed; holds no secret values (gitleaks gate); backend.hcl holds no bucket or account (resolved at init)
}

func usesKubernetes(s *spec.Spec) bool {
	return slices.Contains(s.RuntimesUsed(), "kubernetes")
}

func run(ctx context.Context, c *config.Config, name string, args ...string) error {
	_, err := execx.Run(ctx, execx.Cmd{Name: name, Args: args, Env: ExecEnv(c), Timeout: time.Minute})
	return err
}

func stateKey(s *spec.Spec) string { return s.App + "/" + s.Environment }

// Decision is the AI's choice of cloud and runtime, with its reasoning and cost estimates.
type Decision struct {
	Cloud        string     `json:"cloud"`
	Runtime      string     `json:"runtime"`
	Reason       string     `json:"reason"`
	Estimates    []Estimate `json:"estimates"`
	Alternatives []string   `json:"alternatives"`
	Adjusted     string     `json:"adjusted,omitempty"` // set when a deterministic rule changed the AI's choice
	// Warnings are fit concerns a deterministic rule found but did not correct (for the reviewer).
	Warnings []string `json:"warnings,omitempty"`
}

// Estimate is an approximate monthly cost for one option.
type Estimate struct {
	Option      string  `json:"option"`
	MonthlyUSD  float64 `json:"monthly_usd"`
	Assumptions string  `json:"assumptions"`
}

var decisionSchema = json.RawMessage(`{"type":"object","additionalProperties":false,
"required":["cloud","runtime","reason","estimates","alternatives"],
"properties":{
 "cloud":{"type":"string","enum":["aws","gcp"]},
 "runtime":{"type":"string","enum":["serverless-container","kubernetes","vm","function","compose-host","static"]},
 "reason":{"type":"string"},
 "estimates":{"type":"array","items":{"type":"object","additionalProperties":false,"required":["option","monthly_usd","assumptions"],
   "properties":{"option":{"type":"string"},"monthly_usd":{"type":"number"},"assumptions":{"type":"string"}}}},
 "alternatives":{"type":"array","items":{"type":"string"}}}}`)

// Facts describes what each cloud/runtime can run in this installation, for the selection prompt.
var Facts func(c *config.Config, cloud string) string

// Choose asks the AI for the best cloud and runtime for an application, then applies
// deterministic fit rules (the AI cannot pick an unsupported or unfit option).
func Choose(ctx context.Context, p llm.Provider, c *config.Config, prof *scan.Profile) (*Decision, error) {
	var b strings.Builder
	b.WriteString("## Supported options in this installation\n")
	for _, opt := range Supported {
		cloud, _, _ := strings.Cut(opt, ":")
		if !Enabled(c, cloud) {
			continue
		}
		mods, _ := Modules(c.Root, cloud)
		fmt.Fprintf(&b, "- %s (modules: %s)\n", opt, strings.Join(mods, ", "))
	}
	for _, cloud := range []string{"aws", "gcp"} {
		if Facts != nil && Enabled(c, cloud) {
			fmt.Fprintf(&b, "\n## %s environment facts\n%s\n", strings.ToUpper(cloud), Facts(c, cloud))
		}
	}
	pj, _ := json.Marshal(prof)
	fmt.Fprintf(&b, "\n## Application profile\n```json\n%s\n```\n", pj)

	resp, err := p.Complete(ctx, llm.Request{System: prompts.Target, Prompt: b.String(), Schema: decisionSchema, MaxTokens: 8000, Effort: "medium"})
	if err != nil {
		return nil, err
	}
	d := &Decision{}
	if err := llm.Decode(resp, d); err != nil {
		return nil, err
	}
	applyFitRules(d, prof)
	if !Enabled(c, d.Cloud) {
		return nil, fmt.Errorf("AI chose %s, which is not configured in this installation", d.Cloud)
	}
	if err := Validate(d.Cloud, d.Runtime); err != nil {
		return nil, fmt.Errorf("AI chose an unsupported target %s:%s: %w", d.Cloud, d.Runtime, err)
	}
	return d, nil
}

// applyFitRules enforces requirements the AI must not get wrong, and records softer concerns as
// warnings. Hard corrections: a pure static site is served from a bucket behind a CDN (never a
// container); Cloud Run cannot host TCP datastores; mounted files need ECS or Kubernetes. pgvector alone no longer forces a container (RDS and Cloud SQL support it).
func applyFitRules(d *Decision, prof *scan.Profile) {
	adjust := func(note string) {
		if d.Adjusted != "" {
			note = d.Adjusted + "; " + note
		}
		d.Adjusted = note
	}
	if IsStaticSite(prof) && d.Runtime != "static" {
		adjust(fmt.Sprintf("changed %s:%s to %s:static: the repository is a static site (%s) with no server code; it is served from a private bucket behind a CDN, not a container",
			d.Cloud, d.Runtime, d.Cloud, strings.Join(prof.CurrentPlatform.Evidence, ", ")))
		d.Runtime = "static"
		return
	}
	if d.Cloud == "gcp" && (d.Runtime == "serverless-container" || d.Runtime == "function") && NeedsTCPDatastore(prof) {
		d.Adjusted = fmt.Sprintf("changed %s:%s to gcp:kubernetes: Cloud Run and Cloud Functions cannot host the TCP datastores this app needs", d.Cloud, d.Runtime)
		d.Runtime = "kubernetes"
	}
	// Mounted configuration files are only supported by ecs-service (AWS) and the Kubernetes
	// workload modules. Without this rule the generator cannot satisfy the files guard and
	// fails after its repair budget (eval case injection-app on Cloud Run, 2 of 3 runs).
	if NeedsFileMounts(prof) {
		from := d.Cloud + ":" + d.Runtime
		switch {
		case d.Cloud == "gcp" && d.Runtime != "kubernetes":
			d.Runtime = "kubernetes"
		case d.Cloud == "aws" && (d.Runtime == "function" || d.Runtime == "vm"):
			d.Runtime = "serverless-container"
		}
		if to := d.Cloud + ":" + d.Runtime; to != from {
			adjust(fmt.Sprintf("changed %s to %s: the app mounts configuration files, which only ECS and Kubernetes workloads support here", from, to))
		}
	}
	d.Warnings = append(d.Warnings, fitWarnings(d, prof)...)
}

// IsStaticSite reports whether the scanner found only static web content (index.html, no
// application service, proxy or function).
func IsStaticSite(prof *scan.Profile) bool {
	return prof != nil && prof.CurrentPlatform != nil && prof.CurrentPlatform.Kind == scan.PlatformStatic
}

// fitWarnings records choices that work but ignore context: the app already runs somewhere with
// an equivalent here.
func fitWarnings(d *Decision, prof *scan.Profile) []string {
	var w []string
	if cp := prof.CurrentPlatform; cp != nil {
		if want := PlatformRuntime(d.Cloud, cp.Kind); want != "" && want != d.Runtime && slices.Contains(Supported, d.Cloud+":"+want) {
			w = append(w, fmt.Sprintf("the app runs on %s today (evidence: %s); the equivalent here is %s:%s, but %s:%s was chosen: check that the reason justifies moving it",
				cp.Kind, strings.Join(cp.Evidence, ", "), d.Cloud, want, d.Cloud, d.Runtime))
		}
	}
	return w
}

// NeedsFileMounts reports whether an application or proxy service mounts repository files
// (compose volumes such as an nginx config).
func NeedsFileMounts(prof *scan.Profile) bool {
	for _, s := range prof.Services {
		if (s.Kind == "app" || s.Kind == "proxy") && len(s.Files) > 0 {
			return true
		}
	}
	return false
}

// NeedsTCPDatastore reports whether the app needs a self-hosted TCP datastore (cache, document
// store, or a database whose specialised image has no managed equivalent, such as TimescaleDB)
// that serverless HTTP runtimes cannot host. pgvector and PostGIS are not on the list: RDS
// PostgreSQL 15+ and Cloud SQL support both extensions, so they run on the managed database.
func NeedsTCPDatastore(prof *scan.Profile) bool {
	for _, d := range prof.Datastores {
		switch d.Engine {
		case "redis", "memcached", "mongodb", "rabbitmq", "kafka":
			return true
		}
	}
	for _, s := range prof.Services {
		if s.Kind != "datastore" {
			continue
		}
		img := strings.ToLower(s.Image)
		if strings.Contains(img, "timescale") {
			return true
		}
	}
	return false
}

// SaveDecision records the decision next to the deployment for review and audit.
func SaveDecision(dir string, d *Decision) error {
	if err := os.MkdirAll(dir, 0o755); err != nil { // #nosec G301 -- deployment directory in the repository
		return err
	}
	b, _ := json.MarshalIndent(d, "", "  ")
	return os.WriteFile(filepath.Join(dir, "target-decision.json"), b, 0o600)
}

// Summary is a one-line, human-readable version of the decision.
func (d *Decision) Summary() string {
	var est []string
	for _, e := range d.Estimates {
		est = append(est, fmt.Sprintf("%s ~$%.0f/mo", e.Option, e.MonthlyUSD))
	}
	s := fmt.Sprintf("%s:%s", d.Cloud, d.Runtime)
	if len(est) > 0 {
		s += " (" + strings.Join(est, ", ") + ")"
	}
	return s
}

// Enabled reports whether a cloud is configured for this installation (targets.<cloud>.disabled).
func Enabled(c *config.Config, cloud string) bool {
	switch cloud {
	case "aws":
		return !c.Targets.AWS.Disabled
	case "gcp":
		return !c.Targets.GCP.Disabled
	}
	return false
}

// Modules returns the module names available for a cloud (e.g. "aws").
func Modules(root, cloud string) ([]string, error) {
	entries, err := os.ReadDir(filepath.Join(root, "modules", cloud))
	if err != nil {
		return nil, err
	}
	var names []string
	for _, e := range entries {
		if e.IsDir() && !strings.HasPrefix(e.Name(), "_") && !strings.HasPrefix(e.Name(), ".") {
			if _, err := os.Stat(filepath.Join(root, "modules", cloud, e.Name(), "variables.tf")); err == nil {
				names = append(names, e.Name())
			}
		}
	}
	sort.Strings(names)
	return names, nil
}

// DescribeModules renders every module's interface as Markdown for a prompt.
func DescribeModules(root, cloud string) (string, error) {
	names, err := Modules(root, cloud)
	if err != nil {
		return "", err
	}
	var b strings.Builder
	fmt.Fprintf(&b, "# Module library (%s)\n\nSource for module <name>: \"MODULES/%s/<name>\"\n", cloud, cloud)
	for _, n := range names {
		dir := filepath.Join(root, "modules", cloud, n)
		fmt.Fprintf(&b, "\n## %s\n", n)
		// variables.tf plus any variables_<topic>.tf (e.g. variables_env.tf with environment knobs).
		extra, _ := filepath.Glob(filepath.Join(dir, "variables_*.tf"))
		sort.Strings(extra)
		files := []string{"variables.tf"}
		for _, x := range extra {
			files = append(files, filepath.Base(x))
		}
		for _, f := range append(files, "outputs.tf") {
			src, err := os.ReadFile(filepath.Join(dir, f)) // #nosec G304 -- file of the deployment root
			if err != nil {
				continue
			}
			fmt.Fprintf(&b, "\n### %s\n```hcl\n%s\n```\n", f, strings.TrimSpace(string(src)))
		}
	}
	return b.String(), nil
}
