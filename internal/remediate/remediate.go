// Package remediate is the agent's bounded self-remediation:
//   - Gates: when validation gates block a plan, the AI revises main.tf (only main.tf)
//     and the plan is re-run, up to a fixed number of attempts.
//   - Diagnose: when post-apply health checks fail, the AI diagnoses the cause from
//     redacted events and logs and may propose a main.tf fix that becomes a NEW plan.
//
// Safety is enforced in code: the structural guard and validation still apply, the
// customer-managed key may not be removed, configuration/policies/modules/accepted risks
// are never touched, and nothing here can apply infrastructure.
package remediate

import (
	"context"
	"encoding/json"
	"fmt"
	"regexp"
	"strings"
	"time"

	"infra-pilot/internal/gates"
	"infra-pilot/internal/health"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/prompts"
)

// Attempt records one remediation attempt.
type Attempt struct {
	N           int           `json:"n"`
	Trigger     string        `json:"trigger"`  // gates | health
	Findings    []string      `json:"findings"` // what the agent was asked to fix
	Notes       []string      `json:"notes,omitempty"`
	SpecChanges bool          `json:"spec_changes_needed,omitempty"`
	Result      string        `json:"result"` // resolved | still-blocked | rejected: ...
	Duration    time.Duration `json:"duration_ns"`
}

// Hooks connect the remediator to the pipeline. There is deliberately no apply hook.
type Hooks struct {
	// Current returns the current main.tf in placeholder form.
	Current func() (string, error)
	// Install guards, writes, initialises and validates a candidate main.tf; it returns problems.
	Install func(ctx context.Context, mainTF string) ([]string, error)
	// Restore writes back a previous main.tf after a rejected attempt.
	Restore func(ctx context.Context, mainTF string) error
	// Replan creates a new plan and re-runs the gates (and review); it returns the new gate report.
	Replan func(ctx context.Context) (*gates.Report, error)
}

// Remediator runs the gate-remediation loop.
type Remediator struct {
	LLM   llm.Provider
	Max   int
	Hooks Hooks
	Log   func(format string, a ...any)
}

var remediateSchema = json.RawMessage(`{"type":"object","additionalProperties":false,
"required":["main_tf","spec_changes_needed","notes"],
"properties":{"main_tf":{"type":"string"},"spec_changes_needed":{"type":"boolean"},
"notes":{"type":"array","items":{"type":"string"}}}}`)

type remediation struct {
	MainTF      string   `json:"main_tf"`
	SpecChanges bool     `json:"spec_changes_needed"`
	Notes       []string `json:"notes"`
}

// Blocking returns the blocking findings formatted for the AI (accepted and advisory findings are excluded).
func Blocking(rep *gates.Report) []string {
	var out []string
	for _, f := range rep.Findings {
		if f.Blocking {
			out = append(out, strings.TrimSpace(fmt.Sprintf("%s %s %s: %s", f.Tool, f.ID, f.Resource, f.Title)))
		}
	}
	return out
}

// Prompt builds the remediation request input.
func Prompt(specYAML, mainTF string, blocking []string) string {
	return "## Deployment specification\n```yaml\n" + specYAML + "```\n\n## Current main.tf\n```hcl\n" + mainTF +
		"\n```\n\n## Blocking findings to resolve\n- " + strings.Join(blocking, "\n- ") + "\n"
}

// Gates runs up to Max attempts while rep is blocked. It returns the attempts, the final report and AI usage.
func (r *Remediator) Gates(ctx context.Context, system, specYAML string, rep *gates.Report) ([]Attempt, *gates.Report, []*llm.Response, error) {
	var attempts []Attempt
	var usage []*llm.Response
	for n := 1; rep != nil && rep.Blocked && n <= r.Max; n++ {
		start := time.Now()
		blocking := Blocking(rep)
		a := Attempt{N: n, Trigger: "gates", Findings: blocking}
		current, err := r.Hooks.Current()
		if err != nil {
			return attempts, rep, usage, err
		}
		resp, err := r.LLM.Complete(ctx, llm.Request{System: system, Prompt: Prompt(specYAML, current, blocking), Schema: remediateSchema, MaxTokens: 48000})
		if err != nil {
			return attempts, rep, usage, err
		}
		usage = append(usage, resp)
		var out remediation
		if err := llm.Decode(resp, &out); err != nil {
			return attempts, rep, usage, err
		}
		a.Notes, a.SpecChanges = out.Notes, out.SpecChanges

		if v := HardRules(current, out.MainTF); len(v) > 0 {
			a.Result = "rejected: " + strings.Join(v, "; ")
		} else if problems, err := r.Hooks.Install(ctx, out.MainTF); err != nil {
			return attempts, rep, usage, err
		} else if len(problems) > 0 {
			a.Result = "rejected: " + first(problems)
			if err := r.Hooks.Restore(ctx, current); err != nil {
				return attempts, rep, usage, err
			}
		} else {
			next, err := r.Hooks.Replan(ctx)
			if err != nil {
				return attempts, rep, usage, err
			}
			rep = next
			if rep.Blocked {
				a.Result = fmt.Sprintf("still-blocked (%d blocking)", len(Blocking(rep)))
			} else {
				a.Result = "resolved"
			}
		}
		a.Duration = time.Since(start)
		attempts = append(attempts, a)
		if r.Log != nil {
			r.Log("remediation %d/%d: %d blocking finding(s) -> %s", n, r.Max, len(blocking), a.Result)
		}
	}
	return attempts, rep, usage, nil
}

var (
	kmsArg    = regexp.MustCompile(`(?m)^\s*kms_key_arn\s*=`)
	kmsModule = regexp.MustCompile(`(?m)^\s*module\s+"kms"\s*\{`)
	forbidden = regexp.MustCompile(`(?i)(accepted_risks|infra-pilot\.yaml|policies/|risk[-_ ]register)`)
)

// HardRules checks a candidate against the previous main.tf. These rules are enforced in
// code regardless of what the AI was told.
func HardRules(before, after string) []string {
	var v []string
	if strings.TrimSpace(after) == "" {
		return []string{"empty main.tf"}
	}
	if kmsModule.MatchString(before) && !kmsModule.MatchString(after) {
		v = append(v, `module "kms" was removed`)
	}
	if b, a := len(kmsArg.FindAllString(before, -1)), len(kmsArg.FindAllString(after, -1)); a < b {
		v = append(v, fmt.Sprintf("kms_key_arn removed from %d module(s)", b-a))
	}
	if forbidden.MatchString(after) && !forbidden.MatchString(before) {
		v = append(v, "references configuration, policies or the risk register")
	}
	return v
}

func first(p []string) string {
	if len(p) == 0 {
		return ""
	}
	s := p[0]
	if len(p) > 1 {
		s += fmt.Sprintf(" (+%d more)", len(p)-1)
	}
	return s
}

// GateSystem is the system prompt for gate remediation (instructions + module catalog).
func GateSystem(catalog string) string {
	return prompts.Remediate + "\n\n# Original instructions\n" + prompts.Generate + "\n\n" + catalog
}

// Diagnosis is the AI's analysis of failed health checks.
type Diagnosis struct {
	RootCause string   `json:"root_cause"`
	FixType   string   `json:"fix_type"` // terraform | spec | application | unknown
	MainTF    string   `json:"main_tf"`
	SpecYAML  string   `json:"spec_yaml"`  // fix_type spec: the complete corrected deploy.yaml
	Service   string   `json:"service"`    // fix_type dockerfile: the service whose generated Dockerfile changes
	Dockerfil string   `json:"dockerfile"` // fix_type dockerfile: the complete corrected Dockerfile
	Notes     []string `json:"notes"`
	// Set by infra-pilot, not the AI:
	FixStatus string `json:"fix_status,omitempty"` // proposed-plan | rejected: ... | none
	NewRunID  string `json:"new_run_id,omitempty"`
}

var diagnoseSchema = json.RawMessage(`{"type":"object","additionalProperties":false,
"required":["root_cause","fix_type","main_tf","spec_yaml","service","dockerfile","notes"],
"properties":{"root_cause":{"type":"string"},
"fix_type":{"type":"string","enum":["terraform","spec","dockerfile","application","unknown"]},
"main_tf":{"type":"string"},"spec_yaml":{"type":"string"},"service":{"type":"string"},"dockerfile":{"type":"string"},
"notes":{"type":"array","items":{"type":"string"}}}}`)

// DiagnoseHooks connect diagnosis to the pipeline. There is deliberately no apply hook:
// a proposed fix can only become a new plan that needs human approval.
type DiagnoseHooks struct {
	Current func() (string, error)
	Collect func(ctx context.Context, service string) (string, error) // events + logs (raw)
	Install func(ctx context.Context, mainTF string) ([]string, error)
	Restore func(ctx context.Context, mainTF string) error
	NewPlan func(ctx context.Context) (runID string, err error)
	// Context returns extra material for the AI (generated Dockerfiles); optional.
	Context func() string
}

// Diagnoser analyses failed health checks.
type Diagnoser struct {
	LLM   llm.Provider
	Hooks DiagnoseHooks
}

// Run collects redacted evidence for the failed checks, asks the AI for a diagnosis and,
// for terraform fixes that pass the hard rules, guard and validation, prepares a new plan.
func (d *Diagnoser) Run(ctx context.Context, specYAML string, checks []health.Check) (*Diagnosis, *llm.Response, error) {
	current, err := d.Hooks.Current()
	if err != nil {
		return nil, nil, err
	}
	var ev strings.Builder
	failed := 0
	collected := map[string]bool{}
	for _, c := range checks {
		if c.OK {
			continue
		}
		failed++
		fmt.Fprintf(&ev, "\n### %s (%s; running %s, http %d, url %s)\n%s\n", c.Service, c.Runtime, c.Running, c.HTTP, c.URL, c.Detail)
		for _, svc := range []string{c.Service, c.Via} {
			if svc == "" || collected[svc] {
				continue
			}
			collected[svc] = true
			raw, err := d.Hooks.Collect(ctx, svc)
			if err != nil {
				raw = "evidence unavailable: " + err.Error()
			}
			fmt.Fprintf(&ev, "Evidence for %s:\n%s\n", svc, Redact(raw))
		}
	}
	if failed == 0 {
		return &Diagnosis{RootCause: "all services healthy", FixType: "unknown", FixStatus: "none"}, nil, nil
	}
	prompt := "## Deployment specification\n```yaml\n" + specYAML + "```\n\n## main.tf\n```hcl\n" + current +
		"\n```\n\n## Failed checks and evidence (secrets redacted)\n" + ev.String()
	if d.Hooks.Context != nil {
		prompt += "\n" + d.Hooks.Context()
	}
	resp, err := d.LLM.Complete(ctx, llm.Request{System: prompts.Diagnose, Prompt: prompt, Schema: diagnoseSchema, MaxTokens: 48000})
	if err != nil {
		return nil, nil, err
	}
	diag := &Diagnosis{}
	if err := llm.Decode(resp, diag); err != nil {
		return nil, resp, err
	}
	diag.FixStatus = "none"
	if diag.FixType != "terraform" || strings.TrimSpace(diag.MainTF) == "" {
		return diag, resp, nil
	}
	if v := HardRules(current, diag.MainTF); len(v) > 0 {
		diag.FixStatus = "rejected: " + strings.Join(v, "; ")
		return diag, resp, nil
	}
	problems, err := d.Hooks.Install(ctx, diag.MainTF)
	if err != nil {
		return diag, resp, err
	}
	if len(problems) > 0 {
		diag.FixStatus = "rejected: " + first(problems)
		return diag, resp, d.Hooks.Restore(ctx, current)
	}
	id, err := d.Hooks.NewPlan(ctx)
	if err != nil {
		return diag, resp, err
	}
	diag.FixStatus, diag.NewRunID = "proposed-plan", id
	return diag, resp, nil
}

// secretName matches an environment variable name that looks secret (name/value pairs).
const secretName = `(password|passwd|secret|token|key|credential|apikey|api_key|private)`

var redactions = []struct {
	rx   *regexp.Regexp
	repl string
}{
	// PEM private keys (whole block)
	{regexp.MustCompile(`-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----`), "[REDACTED-PRIVATE-KEY]"},
	// JSON / quoted keys: "SecretString": "...", "password":"..." (AWS CLI and kubectl JSON output)
	{regexp.MustCompile(`(?i)("[A-Z0-9_.-]*(password|passwd|secret|token|api[_-]?key|private[_-]?key|credential)[A-Z0-9_.-]*"\s*:\s*)("(?:[^"\\]|\\.)*"|[^\s,}\[{]+)`), `${1}"[REDACTED]"`},
	// key=value / key: value where the key looks secret
	{regexp.MustCompile(`(?i)\b([A-Z0-9_.-]*(password|passwd|secret|token|api[_-]?key|private[_-]?key|credential)[A-Z0-9_.-]*)(\s*[=:]\s*)("[^"]*"|'[^']*'|\S+)`), "${1}${3}[REDACTED]"},
	// KEY=value / KEY: value for environment-style names that are KEY or end in _KEY (MASTER_KEY,
	// LITELLM_MASTER_KEY). Upper case only and the name must END in KEY, so metric and field names
	// (cache_key_count, KEYS_TOTAL, AWS tag "Key": "Name", S3 Key: path) are left alone.
	{regexp.MustCompile(`(^|[^A-Za-z0-9_.-])((?:[A-Z0-9]+_)*KEY)(\s*[=:]\s*)("[^"]*"|'[^']*'|[^\s"',}\]]+)`), "${1}${2}${3}[REDACTED]"},
	// lower or mixed case key names that are always secret (master_key: in a LiteLLM config,
	// "signingKey": ...), as key=value or a JSON field
	{regexp.MustCompile(`(?i)("?[A-Z0-9_.-]*(?:master|access|secret|signing|encryption|client|license|auth)[_-]?key"?\s*[=:]\s*)("(?:[^"\\]|\\.)*"|'[^']*'|[^\s,}\]]+)`), "${1}[REDACTED]"},
	// name/value pairs (ECS container environment, Kubernetes env) whose name looks secret:
	// {"name": "DB_PASSWORD", "value": "..."} and the reverse order
	{regexp.MustCompile(`(?i)("name"\s*:\s*"[^"]*` + secretName + `[^"]*"\s*,\s*"value"\s*:\s*)"(?:[^"\\]|\\.)*"`), `${1}"[REDACTED]"`},
	{regexp.MustCompile(`(?i)("value"\s*:\s*)"(?:[^"\\]|\\.)*"(\s*,\s*"name"\s*:\s*"[^"]*` + secretName + `[^"]*")`), `${1}"[REDACTED]"${2}`},
	// credentials embedded in URLs
	{regexp.MustCompile(`([a-zA-Z][a-zA-Z0-9+.-]*://)[^/\s:@]+:[^@\s]+@`), "${1}[REDACTED]@"},
	// AWS access key ids
	{regexp.MustCompile(`\b(AKIA|ASIA)[0-9A-Z]{16}\b`), "[REDACTED-AWS-KEY]"},
	// bearer tokens
	{regexp.MustCompile(`(?i)(bearer\s+)[A-Za-z0-9._~+/=-]{8,}`), "${1}[REDACTED]"},
	// well-known API token formats (Anthropic, OpenAI, GitHub, Slack, Google, GitLab, EKS bearer tokens)
	{regexp.MustCompile(`\b(sk-ant-[A-Za-z0-9_-]{20,}|sk-(?:proj-)?[A-Za-z0-9_-]{32,}|gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,}|xox[baprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}|glpat-[A-Za-z0-9_-]{20,}|k8s-aws-v1\.[A-Za-z0-9_-]{20,})`), "[REDACTED-TOKEN]"},
	// JWTs
	{regexp.MustCompile(`\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b`), "[REDACTED-JWT]"},
	// email addresses (IAM user names, STS session names, CloudTrail actors): personal data. The
	// rest of an ARN stays, so "user/<redacted-email>" still says a human IAM user acted.
	{regexp.MustCompile(`\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b`), "<redacted-email>"},
}

// Redact removes secret-looking values from evidence before it is sent to the AI.
func Redact(s string) string {
	for _, r := range redactions {
		s = r.rx.ReplaceAllString(s, r.repl)
	}
	return s
}

// Markdown renders a diagnosis for diagnosis.md.
func (d *Diagnosis) Markdown(app string, checks []health.Check) string {
	var b strings.Builder
	fmt.Fprintf(&b, "# Health diagnosis: %s\n\n## Failed checks\n\n| Service | Running | HTTP | Detail |\n|---|---|---|---|\n", app)
	for _, c := range checks {
		if !c.OK {
			fmt.Fprintf(&b, "| %s | %s | %d | %s |\n", c.Service, c.Running, c.HTTP, strings.ReplaceAll(c.Detail, "|", "\\|"))
		}
	}
	fmt.Fprintf(&b, "\n## Root cause\n\n%s\n\n**Fix type:** %s · **Fix status:** %s\n", d.RootCause, d.FixType, d.FixStatus)
	if d.NewRunID != "" {
		fmt.Fprintf(&b, "\nA corrected plan was prepared as run `%s`. It needs a new human approval: `infra-pilot apply --app %s`.\n", d.NewRunID, app)
	}
	if len(d.Notes) > 0 {
		b.WriteString("\n## Notes\n\n")
		for _, n := range d.Notes {
			fmt.Fprintf(&b, "- %s\n", n)
		}
	}
	return b.String()
}
