// Package config loads infra-pilot.yaml.
package config

import (
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
	"time"

	"gopkg.in/yaml.v3"

	"infra-pilot/internal/approval"
)

// FileName is the configuration file looked up from the working directory upwards.
const FileName = "infra-pilot.yaml"

type Config struct {
	Root string `yaml:"-"` // directory containing the config file (project root)
	// ApprovalPolicy is templates/approval-policy.yaml (DefaultPolicy when absent), loaded by Load.
	ApprovalPolicy approval.Policy `yaml:"-"`
	LLM            LLM             `yaml:"llm"`
	IaC            IaC             `yaml:"iac"`
	Targets        Targets         `yaml:"targets"`
	Gates          Gates           `yaml:"gates"`
	AcceptedRisks  []AcceptedRisk  `yaml:"accepted_risks"`
	Remediation    Remediation     `yaml:"remediation"`
	Sources        Sources         `yaml:"sources"`
	Memory         Memory          `yaml:"memory"`
	Approval       Approval        `yaml:"approval"`
	Runbooks       Runbooks        `yaml:"runbooks"`
	// Runs bounds the run history kept under .infra-pilot/runs/<app>/ (see scale.go).
	Runs Runs `yaml:"runs"`
	// Environments are the environment profiles (dev, staging, ...); see environments.go.
	Environments map[string]Environment `yaml:"environments"`
}

// Memory configures the agent's experience memory (what it learns across runs).
type Memory struct {
	// URL selects the backend: "" or file://<path> (default <root>/.infra-pilot/memory), or
	// postgres://... for a shared, hosted memory. The environment variable INFRA_PILOT_MEMORY_URL
	// overrides it (keeps database credentials out of this file).
	URL string `yaml:"url"`
	// Distill turns a run's events into candidate lessons with one AI call (default true).
	Distill *bool `yaml:"distill"`
	// Model optionally uses a cheaper model for distillation (empty = llm.model).
	Model string `yaml:"model"`
	// PromoteAfter is how many successful runs must reinforce a candidate lesson before it is used (default 2).
	PromoteAfter int `yaml:"promote_after"`
	// MaxPromptChars caps the lessons block added to prompts (default 4000).
	MaxPromptChars int `yaml:"max_prompt_chars"`
	// Disabled turns memory off entirely.
	Disabled bool `yaml:"disabled"`
}

// MemoryURL returns the effective memory backend URL.
func (c *Config) MemoryURL() string {
	if u := os.Getenv("INFRA_PILOT_MEMORY_URL"); u != "" {
		return u
	}
	if c.Memory.URL == "" {
		return "file://" + filepath.Join(c.Root, ".infra-pilot", "memory")
	}
	if rest, ok := strings.CutPrefix(c.Memory.URL, "file://"); ok && !filepath.IsAbs(rest) {
		return "file://" + filepath.Join(c.Root, rest)
	}
	return c.Memory.URL
}

// MemoryDistill reports whether distillation is enabled.
func (c *Config) MemoryDistill() bool { return c.Memory.Distill == nil || *c.Memory.Distill }

// Remediation bounds the agent's self-remediation.
type Remediation struct {
	// MaxAttempts is how many times the agent may revise its Terraform when gates block.
	// nil = default (2); 0 disables remediation.
	MaxAttempts *int `yaml:"max_attempts"`
}

// MaxRemediations returns the effective attempt limit.
func (c *Config) MaxRemediations() int {
	if c.Remediation.MaxAttempts == nil {
		return 2
	}
	if *c.Remediation.MaxAttempts < 0 {
		return 0
	}
	return *c.Remediation.MaxAttempts
}

type LLM struct {
	Provider  string        `yaml:"provider"`
	Model     string        `yaml:"model"`
	Effort    string        `yaml:"effort"`
	Timeout   time.Duration `yaml:"timeout"`
	BaseURL   string        `yaml:"base_url"`
	APIKeyEnv string        `yaml:"api_key_env"`
	// Retries is how many times a model call is retried after a transient failure (HTTP 429 or
	// 5xx, overload, timeouts, dropped connections; internal/llm/retry.go). nil = default (2, i.e. 3
	// attempts); 0 disables retries.
	Retries *int `yaml:"retries"`
}

type IaC struct {
	Binary  string        `yaml:"binary"`
	Timeout time.Duration `yaml:"timeout"`
	// Parallelism is Terraform's -parallelism for plan and apply (default 30). When the AWS
	// provider stops responding, plan is retried at 8 whatever this value is.
	Parallelism int `yaml:"parallelism"`
}

type Targets struct {
	AWS AWSTarget `yaml:"aws"`
	GCP GCPTarget `yaml:"gcp"`
}

type AWSTarget struct {
	Emulator bool   `yaml:"emulator"`
	Endpoint string `yaml:"endpoint"`
	Region   string `yaml:"region"`
	// AccountID: empty on a real account = resolved at run time with aws sts get-caller-identity.
	AccountID string `yaml:"account_id"`
	// StateBucket: empty = INFRA_PILOT_STATE_BUCKET, else infra-pilot-state-<account>-<region code>.
	// Read it through Config.AWSStateBucket().
	StateBucket string `yaml:"state_bucket"`
	// Profile is the AWS CLI profile for a real account (e.g. from `aws login --profile infra-pilot`).
	Profile string `yaml:"profile"`
	// Disabled hides this cloud from target selection (no account configured).
	Disabled bool `yaml:"disabled"`
}

type GCPTarget struct {
	Emulator    bool   `yaml:"emulator"`
	Endpoint    string `yaml:"endpoint"`
	Project     string `yaml:"project"`
	Region      string `yaml:"region"`
	StateBucket string `yaml:"state_bucket"`
	// ContainerEndpoint is the GKE API endpoint. floci-gcp serves GKE in "host mode" on a
	// container.* hostname (default derived from Endpoint: http://container.localhost:<port>/v1/).
	ContainerEndpoint string `yaml:"container_endpoint"`
	// Disabled hides this cloud from target selection (no project configured).
	Disabled bool `yaml:"disabled"`
}

type Gates struct {
	Checkov              bool     `yaml:"checkov"`
	Trivy                bool     `yaml:"trivy"`
	TFLint               bool     `yaml:"tflint"`
	Gitleaks             bool     `yaml:"gitleaks"`
	Conftest             bool     `yaml:"conftest"`
	Infracost            string   `yaml:"infracost"`
	TrivyBlockSeverities []string `yaml:"trivy_block_severities"`
}

// Find locates infra-pilot.yaml from dir upwards.
func Find(dir string) (string, error) {
	d, err := filepath.Abs(dir)
	if err != nil {
		return "", err
	}
	for {
		p := filepath.Join(d, FileName)
		if _, err := os.Stat(p); err == nil {
			return p, nil
		}
		parent := filepath.Dir(d)
		if parent == d {
			return "", fmt.Errorf("%s not found in %s or any parent directory", FileName, dir)
		}
		d = parent
	}
}

// Load reads and validates the configuration file at path.
func Load(path string) (*Config, error) {
	b, err := os.ReadFile(path) // #nosec G304 -- configuration file chosen by the engineer (--config)
	if err != nil {
		return nil, err
	}
	c := &Config{}
	if err := yaml.Unmarshal(b, c); err != nil {
		return nil, fmt.Errorf("%s: %w", path, err)
	}
	c.Root = filepath.Dir(path)
	if abs, err := filepath.Abs(c.Root); err == nil {
		c.Root = abs // Terraform runs inside deployment folders, so a relative root breaks -backend-config paths
	}
	c.defaults()
	pol, err := approval.LoadPolicy(filepath.Join(c.Root, ApprovalPolicyFile))
	if err != nil {
		return nil, err
	}
	c.ApprovalPolicy = pol
	return c, c.validate()
}

// ApprovalPolicyFile and GuardrailsFile are the enforced templates, relative to the project root.
const (
	ApprovalPolicyFile = "templates/approval-policy.yaml"
	GuardrailsFile     = "templates/guardrails.yaml"
)

// GuardrailsPath returns the absolute path of the guardrails file.
func (c *Config) GuardrailsPath() string { return filepath.Join(c.Root, GuardrailsFile) }

func (c *Config) defaults() {
	c.approvalDefaults()
	if c.Memory.PromoteAfter <= 0 {
		c.Memory.PromoteAfter = 2
	}
	if c.Memory.MaxPromptChars <= 0 {
		c.Memory.MaxPromptChars = 4000
	}
	if c.LLM.Provider == "" {
		c.LLM.Provider = "claude-code"
	}
	if c.LLM.Effort == "" {
		c.LLM.Effort = "high"
	}
	if c.LLM.Timeout == 0 {
		c.LLM.Timeout = 15 * time.Minute
	}
	if c.IaC.Binary == "" {
		c.IaC.Binary = "terraform"
	}
	if c.IaC.Timeout == 0 {
		c.IaC.Timeout = 20 * time.Minute
	}
	if c.IaC.Parallelism == 0 {
		c.IaC.Parallelism = DefaultParallelism
	}
	if c.Approval.AutoFixRounds == 0 {
		c.Approval.AutoFixRounds = 3
	}
	if c.Targets.AWS.Region == "" {
		c.Targets.AWS.Region = "us-east-1"
	}
	// Real accounts: an empty account_id is resolved at run time (aws sts get-caller-identity) and
	// an empty state_bucket is derived from it (see AWSStateBucket), so neither is committed.
	if c.Targets.AWS.AccountID == "" && c.Targets.AWS.Emulator {
		c.Targets.AWS.AccountID = "000000000000"
	}
	if c.Targets.AWS.StateBucket == "" && c.Targets.AWS.Emulator {
		c.Targets.AWS.StateBucket = "infra-pilot-state"
	}
	if c.Targets.GCP.Endpoint == "" {
		c.Targets.GCP.Endpoint = "http://localhost:4588"
	}
	if c.Targets.GCP.Project == "" {
		c.Targets.GCP.Project = "infra-pilot-local"
	}
	if c.Targets.GCP.Region == "" {
		c.Targets.GCP.Region = "us-central1"
	}
	if c.Targets.GCP.StateBucket == "" {
		c.Targets.GCP.StateBucket = "infra-pilot-state-gcp"
	}
	if c.Targets.GCP.ContainerEndpoint == "" && c.Targets.GCP.Emulator {
		c.Targets.GCP.ContainerEndpoint = strings.Replace(strings.TrimRight(c.Targets.GCP.Endpoint, "/"), "localhost", "container.localhost", 1) + "/v1/"
	}
	if len(c.Gates.TrivyBlockSeverities) == 0 {
		c.Gates.TrivyBlockSeverities = []string{"CRITICAL", "HIGH"}
	}
}

func (c *Config) validate() error {
	switch c.LLM.Provider {
	case "claude-code", "anthropic":
	case "openai-compatible":
		if c.LLM.BaseURL == "" || c.LLM.Model == "" {
			return fmt.Errorf("llm: openai-compatible needs base_url and model")
		}
	default:
		return fmt.Errorf("llm.provider %q: use claude-code, anthropic or openai-compatible", c.LLM.Provider)
	}
	if err := c.validateRisks(); err != nil {
		return err
	}
	if err := c.validateEnvironments(); err != nil {
		return err
	}
	if err := c.validateScale(); err != nil {
		return err
	}
	if err := c.validateRunbooks(); err != nil {
		return err
	}
	return c.validateApproval()
}

// Approval selects how a plan is approved.
type Approval struct {
	// Mode: "terminal" (type yes in an interactive terminal) or "pr" (approve a GitHub pull request).
	Mode         string        `yaml:"mode"`
	GitHub       GitHub        `yaml:"github"`
	PollInterval time.Duration `yaml:"poll_interval"`
	WaitTimeout  time.Duration `yaml:"wait_timeout"`
	// DelegatedRealCloudApps is the pre-12-Dec opt-in list. It had no expiry or scope (finding
	// M-12) and is refused when non-empty: use Delegations.
	DelegatedRealCloudApps []string `yaml:"delegated_real_cloud_apps"`
	// Delegations are the scoped, expiring grants that let INFRA_PILOT_DELEGATED_APPROVAL approve
	// on a real cloud (internal/approval/delegation.go). Empty by default; revoke by removing an
	// entry or setting revoked: true.
	Delegations []approval.Grant `yaml:"delegations"`
	// AutoFixRounds is how many self-healing rounds may follow an approved deploy whose end-to-end
	// checks fail (default 3; -1 disables). A round is applied without asking only in dev, for a
	// wiring-only plan (no IAM, ingress or listener change) and within an active grant with action
	// auto-fix; every other round asks for the typed approval (pipeline (*P).autoApprove).
	AutoFixRounds int `yaml:"auto_fix_rounds"`
}

// GitHub configures pull-request approval through a deployments repository.
type GitHub struct {
	// Repo is the deployments repository, "<owner>/<name>". The agent pushes branches and opens PRs there.
	Repo string `yaml:"repo"`
	// BaseBranch is the branch PRs target (default main).
	BaseBranch string `yaml:"base_branch"`
	// Workdir holds the agent's clone of Repo (relative to the project root).
	Workdir string `yaml:"workdir"`
	// Approvers are GitHub logins or "org/team" slugs whose approval counts.
	Approvers []string `yaml:"approvers"`
	// RequiredApprovals is how many distinct authorised approvals are needed (default 1).
	RequiredApprovals int `yaml:"required_approvals"`
	// AllowCommentApproval lets an "/approve" comment from an approver count (solo sandboxes only,
	// where the PR author cannot approve their own PR). Recorded as method "comment".
	AllowCommentApproval bool `yaml:"allow_comment_approval"`
	// ExcludeApps are never pushed to GitHub (e.g. internal repositories used for local tests).
	ExcludeApps []string `yaml:"exclude_apps"`
	// TokenEnv optionally names an environment variable holding a bot token for gh (GH_TOKEN).
	TokenEnv string `yaml:"token_env"`
}

// PRMode reports whether approvals go through GitHub pull requests.
func (c *Config) PRMode() bool { return c.Approval.Mode == "pr" }

// GitOpsDir returns the absolute path of the deployments repository clone.
func (c *Config) GitOpsDir() string {
	if filepath.IsAbs(c.Approval.GitHub.Workdir) {
		return c.Approval.GitHub.Workdir
	}
	return filepath.Join(c.Root, c.Approval.GitHub.Workdir)
}

// Excluded reports whether an app must never be pushed to GitHub.
func (c *Config) Excluded(app string) bool {
	return slices.Contains(c.Approval.GitHub.ExcludeApps, app)
}

func (c *Config) approvalDefaults() {
	a := &c.Approval
	if a.Mode == "" {
		a.Mode = "terminal"
	}
	if a.GitHub.BaseBranch == "" {
		a.GitHub.BaseBranch = "main"
	}
	if a.GitHub.Workdir == "" {
		a.GitHub.Workdir = filepath.Join(".infra-pilot", "gitops")
	}
	if a.GitHub.RequiredApprovals <= 0 {
		a.GitHub.RequiredApprovals = 1
	}
	if a.PollInterval <= 0 {
		a.PollInterval = 30 * time.Second
	}
	if a.WaitTimeout <= 0 {
		a.WaitTimeout = 24 * time.Hour
	}
}

func (c *Config) validateApproval() error {
	a := c.Approval
	if len(a.DelegatedRealCloudApps) > 0 {
		return fmt.Errorf("approval.delegated_real_cloud_apps is no longer supported (no scope, no expiry: finding M-12); add a scoped, expiring grant to approval.delegations instead")
	}
	if err := approval.ValidateGrants(a.Delegations, &c.ApprovalPolicy); err != nil {
		return err
	}
	switch a.Mode {
	case "terminal":
		return nil
	case "pr":
	default:
		return fmt.Errorf("approval.mode %q: use terminal or pr", a.Mode)
	}
	owner, name, ok := strings.Cut(a.GitHub.Repo, "/")
	if !ok || owner == "" || name == "" || strings.Contains(name, "/") {
		return fmt.Errorf("approval.github.repo must be <owner>/<name> when approval.mode is pr")
	}
	if len(a.GitHub.Approvers) == 0 {
		return fmt.Errorf("approval.github.approvers must list at least one GitHub login or org/team")
	}
	if a.GitHub.RequiredApprovals > len(a.GitHub.Approvers) && !hasTeam(a.GitHub.Approvers) {
		return fmt.Errorf("approval.github.required_approvals (%d) exceeds the number of approvers", a.GitHub.RequiredApprovals)
	}
	return nil
}

func hasTeam(approvers []string) bool {
	for _, a := range approvers {
		if strings.Contains(a, "/") {
			return true
		}
	}
	return false
}

// Runbooks configures runbook-based remediation (`infra-pilot triage`).
type Runbooks struct {
	// Dir holds the catalogue (default <root>/runbooks).
	Dir string `yaml:"dir"`
	// AutoApproveSafeInDev lets triage run a runbook with risk "safe" in the dev environment
	// without asking (default false), and only while an approval.delegations grant with action
	// auto-runbook covers the app (scoped, expiring, recorded with its delegator). Every other
	// runbook, and every other environment, needs a human or delegated approval.
	AutoApproveSafeInDev bool `yaml:"auto_approve_safe_in_dev"`
	// InvestigateSteps bounds the read-only investigation loop that triage runs before it asks
	// for a root cause (default 10; a negative value switches the loop off).
	InvestigateSteps int `yaml:"investigate_steps"`
	// ExecuteProfile is an optional AWS CLI profile used only to execute an approved runbook's
	// steps (runbook.Execute: after the approval is verified and the steps are prepared again and
	// match what was approved). Alarm reads, evidence, the investigation loop, the preparation
	// shown for approval and the re-verification keep targets.aws.profile. Empty (default) = one
	// profile for everything. Ignored on the emulator.
	ExecuteProfile string `yaml:"execute_profile"`
}

// profileNameRx is the accepted syntax of an AWS CLI profile name.
var profileNameRx = regexp.MustCompile(`^[A-Za-z0-9][A-Za-z0-9_.@+=,-]{0,63}$`)

func (c *Config) validateRunbooks() error {
	p := c.Runbooks.ExecuteProfile
	if p == "" {
		return nil
	}
	if !profileNameRx.MatchString(p) {
		return fmt.Errorf("runbooks.execute_profile %q is not a valid AWS profile name (letters, digits and _ . @ + = , -; at most 64 characters)", p)
	}
	if p == c.Targets.AWS.Profile {
		return fmt.Errorf("runbooks.execute_profile %q is the same as targets.aws.profile, so it separates nothing; leave it empty to use one profile", p)
	}
	return nil
}

// RunbookExecuteEnv returns env (a target ExecEnv) with AWS_PROFILE set to
// runbooks.execute_profile, for runbook.Exec.ExecuteEnv. It returns nil (run with env unchanged)
// when no execute profile is configured or the AWS target is the emulator.
func (c *Config) RunbookExecuteEnv(env []string) []string {
	p := c.Runbooks.ExecuteProfile
	if p == "" || c.Targets.AWS.Emulator {
		return nil
	}
	out := make([]string, 0, len(env)+1)
	for _, kv := range env {
		if !strings.HasPrefix(kv, "AWS_PROFILE=") {
			out = append(out, kv)
		}
	}
	return append(out, "AWS_PROFILE="+p)
}

// Steps returns the step limit of the triage investigation loop (0 = off).
func (r Runbooks) Steps() int {
	switch {
	case r.InvestigateSteps < 0:
		return 0
	case r.InvestigateSteps == 0:
		return 10
	}
	return r.InvestigateSteps
}

// RunbooksDir returns the absolute path of the runbook catalogue.
func (c *Config) RunbooksDir() string {
	switch {
	case c.Runbooks.Dir == "":
		return filepath.Join(c.Root, "runbooks")
	case filepath.IsAbs(c.Runbooks.Dir):
		return c.Runbooks.Dir
	}
	return filepath.Join(c.Root, c.Runbooks.Dir)
}

// Sources controls where generated Terraform may come from, beyond the internal module library.
//
//	Tier 1: internal module library (always allowed)
//	Tier 2: public registry modules whose source starts with an allowlisted prefix, pinned to an exact version
//	Tier 3: raw provider resources in custom.tf, named custom_*, for types in the provider schema
type Sources struct {
	RegistryAllowlist []string `yaml:"registry_allowlist"`
	// CustomResources enables Tier 3. nil = default (true).
	CustomResources *bool `yaml:"custom_resources"`
}

// DefaultRegistryAllowlist is used when sources.registry_allowlist is not set.
var DefaultRegistryAllowlist = []string{"terraform-aws-modules/", "terraform-google-modules/"}

// RegistryAllowlist returns the effective allowlist of registry source prefixes.
func (c *Config) RegistryAllowlist() []string {
	if len(c.Sources.RegistryAllowlist) == 0 {
		return DefaultRegistryAllowlist
	}
	return c.Sources.RegistryAllowlist
}

// CustomResourcesAllowed reports whether Tier 3 (raw resources in custom.tf) is enabled.
func (c *Config) CustomResourcesAllowed() bool {
	return c.Sources.CustomResources == nil || *c.Sources.CustomResources
}

// RegistryAllowed reports whether a registry module source matches the allowlist.
func (c *Config) RegistryAllowed(source string) bool {
	for _, p := range c.RegistryAllowlist() {
		if p != "" && strings.HasPrefix(source, p) {
			return true
		}
	}
	return false
}
