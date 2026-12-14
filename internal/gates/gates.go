// Package gates runs the validation controls concurrently, normalises their
// findings, applies the risk-acceptance register and decides whether the plan is blocked.
// Controls fail closed: a control that cannot run blocks the apply.
package gates

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"slices"
	"sort"
	"strings"
	"sync"
	"time"

	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
)

type Finding struct {
	Tool     string `json:"tool"`
	ID       string `json:"id"`
	Title    string `json:"title"`
	Severity string `json:"severity,omitempty"`
	Resource string `json:"resource,omitempty"`
	Blocking bool   `json:"blocking"`
	Accepted string `json:"accepted_reason,omitempty"`
	// AcceptanceExpired names a risk-register entry that would have accepted this finding but has expired.
	AcceptanceExpired string `json:"acceptance_expired,omitempty"`
	// Verified is set when the plan itself proves the finding is a scanner false positive (source
	// "verified-false-positive", see s3verify.go); it names the linked resource and the settings checked.
	Verified string `json:"verified_false_positive,omitempty"`
}

type ToolResult struct {
	Tool     string        `json:"tool"`
	Status   string        `json:"status"` // passed | findings | skipped | error
	Detail   string        `json:"detail,omitempty"`
	Findings int           `json:"findings"`
	Duration time.Duration `json:"duration_ns"`
}

type Report struct {
	Environment string       `json:"environment"`
	App         string       `json:"app,omitempty"` // deploy.yaml app, for app-scoped risk-register entries
	Tools       []ToolResult `json:"tools"`
	Findings    []Finding    `json:"findings"`
	MonthlyCost string       `json:"monthly_cost,omitempty"`
	Blocked     bool         `json:"blocked"`
}

// Inputs to the gates.
type Inputs struct {
	TFDir    string
	PlanJSON string
	Env      string // deployment environment, for the risk register
	App      string // deploy.yaml app, for app-scoped risk-register entries
	ExecEnv  []string
	VarFiles []string // Terraform var files used for the plan (absolute paths)
	RepoDir  string   // application repository, scanned for committed secrets (advisory)
	Cloud    string   // aws | gcp: selects the TFLint ruleset (default aws)
	// Spec context for organisation policies (conftest --data).
	PublicServices   []string
	CDNOriginBuckets []string
	// Environment profile checked by the "environment" gate (nil or no requirements: skipped).
	Profile    *config.Environment
	RealAWS    bool     // real AWS account (the CDN front door is required only there)
	Datastores []string // spec datastore names (their container services stay single-task)
}

type gate struct {
	name    string
	enabled bool
	run     func(ctx context.Context, in Inputs) ([]Finding, string, error)
}

// Run executes all enabled gates concurrently.
func Run(ctx context.Context, c *config.Config, in Inputs) *Report {
	gs := []gate{
		{"tflint", c.Gates.TFLint, func(ctx context.Context, in Inputs) ([]Finding, string, error) { return tflint(ctx, c, in) }},
		{"checkov", c.Gates.Checkov, func(ctx context.Context, in Inputs) ([]Finding, string, error) { return checkov(ctx, c, in) }},
		{"trivy", c.Gates.Trivy, func(ctx context.Context, in Inputs) ([]Finding, string, error) { return trivy(ctx, c, in) }},
		{"gitleaks", c.Gates.Gitleaks, func(ctx context.Context, in Inputs) ([]Finding, string, error) { return gitleaks(ctx, c, in) }},
		{"app-secrets", c.Gates.Gitleaks && in.RepoDir != "", appSecrets},
		{"conftest", c.Gates.Conftest, func(ctx context.Context, in Inputs) ([]Finding, string, error) { return conftest(ctx, c, in) }},
		{"infracost", c.Gates.Infracost != "" && c.Gates.Infracost != "off", infracost},
		// Always on: environment profiles are requirements, not an optional scanner.
		{"environment", true, environment},
	}
	rep := &Report{Environment: in.Env, App: in.App}
	var mu sync.Mutex
	var wg sync.WaitGroup
	for _, g := range gs {
		if !g.enabled {
			rep.Tools = append(rep.Tools, ToolResult{Tool: g.name, Status: "skipped", Detail: "disabled in configuration"})
			continue
		}
		wg.Add(1)
		go func(g gate) {
			defer wg.Done()
			start := time.Now()
			fs, detail, err := g.run(ctx, in)
			tr := ToolResult{Tool: g.name, Duration: time.Since(start), Detail: detail, Findings: len(fs)}
			switch {
			case err == errSkipped:
				tr.Status = "skipped"
			case err != nil:
				tr.Status, tr.Detail = "error", err.Error()
				fs = append(fs, Finding{Tool: g.name, ID: "GATE-ERROR", Title: "control failed to run: " + firstLine(err.Error()), Blocking: true})
			case len(fs) > 0:
				tr.Status = "findings"
			default:
				tr.Status = "passed"
			}
			mu.Lock()
			defer mu.Unlock()
			rep.Tools = append(rep.Tools, tr)
			rep.Findings = append(rep.Findings, fs...)
			if g.name == "infracost" && err == nil {
				rep.MonthlyCost = detail
			}
		}(g)
	}
	wg.Wait()
	finalise(rep, c)
	return rep
}

// finalise applies the risk-acceptance register for rep.Environment and rep.App (entries may also be
// scoped to resource addresses and expire), decides
// whether the plan is blocked, and sorts tools and findings (blocking first).
func finalise(rep *Report, c *config.Config) {
	rep.Blocked = false
	for i := range rep.Findings {
		f := &rep.Findings[i]
		if f.ID != "GATE-ERROR" && !strings.HasPrefix(f.ID, EnvPrefix) && f.Verified == "" {
			r, expired := c.AcceptedFor(config.RiskQuery{ID: f.ID, Env: rep.Environment, App: rep.App, Resource: f.Resource})
			if r != "" {
				f.Accepted, f.Blocking = r, false
			} else if expired != "" {
				f.AcceptanceExpired = expired
			}
		}
		if f.Blocking {
			rep.Blocked = true
		}
	}
	sort.Slice(rep.Tools, func(i, j int) bool { return rep.Tools[i].Tool < rep.Tools[j].Tool })
	sort.SliceStable(rep.Findings, func(i, j int) bool {
		a, b := rep.Findings[i], rep.Findings[j]
		if a.Blocking != b.Blocking {
			return a.Blocking
		}
		if a.Tool != b.Tool {
			return a.Tool < b.Tool
		}
		return a.ID+a.Resource < b.ID+b.Resource
	})
}

// Counts returns blocking, accepted (risk register) and advisory totals. Verified false positives are
// in none of them: see VerifiedCount.
func (r *Report) Counts() (blocking, accepted, advisory int) {
	for _, f := range r.Findings {
		switch {
		case f.Blocking:
			blocking++
		case f.Accepted != "":
			accepted++
		case f.Verified != "":
		default:
			advisory++
		}
	}
	return
}

// VerifiedCount returns the number of plan-verified false positives.
func (r *Report) VerifiedCount() int {
	n := 0
	for _, f := range r.Findings {
		if !f.Blocking && f.Accepted == "" && f.Verified != "" {
			n++
		}
	}
	return n
}

var errSkipped = fmt.Errorf("skipped")

func run(ctx context.Context, in Inputs, name string, args ...string) (execx.Result, error) {
	return execx.Run(ctx, execx.Cmd{Name: name, Args: args, Env: in.ExecEnv, Timeout: 10 * time.Minute})
}

// ---- TFLint: provider-aware linting; errors block.
func tflint(ctx context.Context, c *config.Config, in Inputs) ([]Finding, string, error) {
	cloud := in.Cloud
	if cloud == "" {
		cloud = "aws"
	}
	cfg := filepath.Join(c.Root, "policies", "tflint", cloud+".hcl")
	if _, err := run(ctx, in, "tflint", "--init", "--config", cfg, "--chdir", in.TFDir); err != nil {
		return nil, "", err
	}
	args := []string{"--config", cfg, "--chdir", in.TFDir, "--call-module-type=all", "--format", "json"}
	for _, vf := range in.VarFiles {
		args = append(args, "--var-file", vf)
	}
	res, err := run(ctx, in, "tflint", args...)
	fs, perr := parseTFLint([]byte(res.Stdout))
	if perr != nil {
		if err != nil {
			return nil, "", err
		}
		return nil, "", perr
	}
	return fs, "", nil
}

// parseTFLint parses `tflint --format json`. Rule errors block; tool errors are returned as an error.
func parseTFLint(b []byte) ([]Finding, error) {
	var out struct {
		Issues []struct {
			Rule struct {
				Name     string `json:"name"`
				Severity string `json:"severity"`
			} `json:"rule"`
			Message string `json:"message"`
			Range   struct {
				Filename string `json:"filename"`
				Start    struct {
					Line int `json:"line"`
				} `json:"start"`
			} `json:"range"`
		} `json:"issues"`
		Errors []struct {
			Message string `json:"message"`
		} `json:"errors"`
	}
	if err := json.Unmarshal(b, &out); err != nil {
		return nil, err
	}
	if len(out.Errors) > 0 {
		return nil, fmt.Errorf("tflint: %s", out.Errors[0].Message)
	}
	var fs []Finding
	for _, i := range out.Issues {
		fs = append(fs, Finding{Tool: "tflint", ID: i.Rule.Name, Title: i.Message, Severity: i.Rule.Severity,
			Resource: fmt.Sprintf("%s:%d", filepath.Base(i.Range.Filename), i.Range.Start.Line), Blocking: i.Rule.Severity == "error"})
	}
	return fs, nil
}

// ---- Checkov on the resolved plan; every failed check blocks unless accepted.
// Custom checks in policies/checkov (CKV_IP_*) cover gaps measured in the scanner evaluation.
func checkov(ctx context.Context, c *config.Config, in Inputs) ([]Finding, string, error) {
	res, err := run(ctx, in, "checkov", "-f", in.PlanJSON, "--framework", "terraform_plan",
		"--external-checks-dir", filepath.Join(c.Root, "policies", "checkov"), "-o", "json", "--quiet", "--compact")
	if strings.TrimSpace(res.Stdout) == "" {
		if err != nil {
			return nil, "", err
		}
		return nil, "", nil
	}
	fs, perr := parseCheckov([]byte(res.Stdout))
	return fs, "", perr
}

// parseCheckov parses `checkov -o json` (one object, or an array of objects when
// several frameworks run). Every failed check blocks.
func parseCheckov(b []byte) ([]Finding, error) {
	raw := strings.TrimSpace(string(b))
	if raw == "" {
		return nil, nil
	}
	type result struct {
		Results struct {
			Failed []struct {
				ID       string `json:"check_id"`
				Name     string `json:"check_name"`
				Resource string `json:"resource"`
				Severity string `json:"severity"`
			} `json:"failed_checks"`
		} `json:"results"`
	}
	var docs []result
	if strings.HasPrefix(raw, "[") {
		if err := json.Unmarshal([]byte(raw), &docs); err != nil {
			return nil, err
		}
	} else {
		var d result
		if err := json.Unmarshal([]byte(raw), &d); err != nil {
			return nil, err
		}
		docs = []result{d}
	}
	var fs []Finding
	for _, d := range docs {
		for _, f := range d.Results.Failed {
			fs = append(fs, Finding{Tool: "checkov", ID: f.ID, Title: f.Name, Severity: f.Severity, Resource: f.Resource, Blocking: true})
		}
	}
	return fs, nil
}

// ---- Trivy on the plan; configured severities block.
func trivy(ctx context.Context, c *config.Config, in Inputs) ([]Finding, string, error) {
	res, err := run(ctx, in, "trivy", "config", "--quiet", "--format", "json", in.PlanJSON)
	if err != nil && res.Stdout == "" {
		return nil, "", err
	}
	fs, perr := parseTrivy([]byte(res.Stdout), c.Gates.TrivyBlockSeverities)
	if perr != nil {
		return fs, "", perr
	}
	// Re-check the split-S3 false positives against the plan (an unreadable plan changes nothing).
	plan, _ := os.ReadFile(in.PlanJSON)
	fs = verifyPlanFalsePositives(fs, plan)
	detail := ""
	if n := countVerified(fs); n > 0 {
		detail = fmt.Sprintf("%d verified false positive(s)", n)
	}
	return fs, detail, nil
}

func countVerified(fs []Finding) int {
	n := 0
	for _, f := range fs {
		if f.Verified != "" {
			n++
		}
	}
	return n
}

// parseTrivy parses `trivy config --format json`. Only FAIL results count; the
// configured severities block.
func parseTrivy(b []byte, blockSeverities []string) ([]Finding, error) {
	if strings.TrimSpace(string(b)) == "" {
		return nil, nil
	}
	var out struct {
		Results []struct {
			Misconfigurations []struct {
				ID            string `json:"ID"`
				Title         string `json:"Title"`
				Severity      string `json:"Severity"`
				Status        string `json:"Status"`
				CauseMetadata struct {
					Resource string `json:"Resource"`
				} `json:"CauseMetadata"`
			} `json:"Misconfigurations"`
		} `json:"Results"`
	}
	if err := json.Unmarshal(b, &out); err != nil {
		return nil, err
	}
	var fs []Finding
	for _, r := range out.Results {
		for _, m := range r.Misconfigurations {
			if m.Status != "FAIL" {
				continue
			}
			fs = append(fs, Finding{Tool: "trivy", ID: m.ID, Title: m.Title, Severity: m.Severity, Resource: m.CauseMetadata.Resource,
				Blocking: slices.Contains(blockSeverities, m.Severity)})
		}
	}
	return fs, nil
}

// ---- gitleaks on the generated Terraform; any leak blocks.
func gitleaks(ctx context.Context, c *config.Config, in Inputs) ([]Finding, string, error) {
	f, err := os.CreateTemp("", "gitleaks-*.json")
	if err != nil {
		return nil, "", err
	}
	_ = f.Close() // only the name is used: the tool writes the report
	defer os.Remove(f.Name())
	args := []string{"dir", in.TFDir, "--no-banner", "--exit-code", "0", "-f", "json", "-r", f.Name()}
	// The repository config excludes downloaded third-party code (.terraform/, e.g. Tier 2 registry
	// modules) and local state; generated files are still scanned.
	if cfg := filepath.Join(c.Root, ".gitleaks.toml"); fileExists(cfg) {
		args = append(args, "-c", cfg)
	}
	_, rerr := run(ctx, in, "gitleaks", args...)
	if rerr != nil {
		return nil, "", rerr
	}
	b, _ := os.ReadFile(f.Name())
	fs, perr := parseGitleaks(b)
	return fs, "", perr
}

// parseGitleaks parses a gitleaks JSON report. Every leak blocks.
func parseGitleaks(b []byte) ([]Finding, error) {
	var leaks []struct {
		RuleID    string `json:"RuleID"`
		File      string `json:"File"`
		StartLine int    `json:"StartLine"`
	}
	if strings.TrimSpace(string(b)) != "" {
		if err := json.Unmarshal(b, &leaks); err != nil {
			return nil, err
		}
	}
	var fs []Finding
	for _, l := range leaks {
		fs = append(fs, Finding{Tool: "gitleaks", ID: l.RuleID, Title: "possible secret in generated code", Severity: "CRITICAL",
			Resource: fmt.Sprintf("%s:%d", filepath.Base(l.File), l.StartLine), Blocking: true})
	}
	return fs, nil
}

// ---- Conftest organisation policies on the plan; deny blocks, warn advises.
func conftest(ctx context.Context, c *config.Config, in Inputs) ([]Finding, string, error) {
	dataFile, err := specData(in)
	if err != nil {
		return nil, "", err
	}
	defer os.Remove(dataFile)
	res, err := run(ctx, in, "conftest", "test", "--policy", filepath.Join(c.Root, "policies", "terraform"),
		"--data", dataFile, "--namespace", "infrapilot", "--no-color", "-o", "json", in.PlanJSON)
	if err != nil && res.Stdout == "" {
		return nil, "", err
	}
	fs, perr := parseConftest([]byte(res.Stdout))
	return fs, "", perr
}

// specData writes the spec context the policies need (public services, CDN origin buckets).
func specData(in Inputs) (string, error) {
	f, err := os.CreateTemp("", "infrapilot-spec-*.json")
	if err != nil {
		return "", err
	}
	pub, cdn := in.PublicServices, in.CDNOriginBuckets
	if pub == nil {
		pub = []string{}
	}
	if cdn == nil {
		cdn = []string{}
	}
	b, _ := json.Marshal(map[string]any{"infrapilot_spec": map[string]any{"public_services": pub, "cdn_origin_buckets": cdn}})
	_, err = f.Write(b)
	if cerr := f.Close(); err == nil {
		err = cerr // a short write of the policy data must fail the gate, not pass it silently
	}
	return f.Name(), err
}

// parseConftest parses `conftest test -o json`. Failures (deny) block; warnings advise.
func parseConftest(b []byte) ([]Finding, error) {
	if strings.TrimSpace(string(b)) == "" {
		return nil, nil
	}
	var out []struct {
		Failures []struct {
			Msg string `json:"msg"`
		} `json:"failures"`
		Warnings []struct {
			Msg string `json:"msg"`
		} `json:"warnings"`
	}
	if err := json.Unmarshal(b, &out); err != nil {
		return nil, err
	}
	var fs []Finding
	for _, r := range out {
		for _, f := range r.Failures {
			id, title := splitPolicyMsg(f.Msg)
			fs = append(fs, Finding{Tool: "conftest", ID: id, Title: title, Severity: "HIGH", Blocking: true})
		}
		for _, w := range r.Warnings {
			id, title := splitPolicyMsg(w.Msg)
			fs = append(fs, Finding{Tool: "conftest", ID: id, Title: title, Severity: "MEDIUM"})
		}
	}
	return fs, nil
}

func splitPolicyMsg(m string) (string, string) {
	id, rest, ok := strings.Cut(m, " ")
	if !ok {
		return "POLICY", m
	}
	return id, rest
}

// ---- Infracost (optional): monthly cost estimate; never blocks.
func infracost(ctx context.Context, in Inputs) ([]Finding, string, error) {
	if os.Getenv("INFRACOST_API_KEY") == "" {
		return nil, "no INFRACOST_API_KEY", errSkipped
	}
	res, err := run(ctx, in, "infracost", "breakdown", "--path", in.PlanJSON, "--format", "json", "--log-level", "error")
	if err != nil {
		return nil, "", err
	}
	var out struct {
		Currency         string `json:"currency"`
		TotalMonthlyCost string `json:"totalMonthlyCost"`
	}
	if err := json.Unmarshal([]byte(res.Stdout), &out); err != nil {
		return nil, "", err
	}
	return nil, fmt.Sprintf("%s %s/month", out.TotalMonthlyCost, out.Currency), nil
}

func firstLine(s string) string {
	l, _, _ := strings.Cut(s, "\n")
	return l
}

func fileExists(p string) bool { _, err := os.Stat(p); return err == nil }

// ---- gitleaks on the application repository: secrets committed by the application
// itself. Advisory (the code is not ours to change), but surfaced in the review so the
// secret is rotated and never reused in the deployment. Values are never recorded.
func appSecrets(ctx context.Context, in Inputs) ([]Finding, string, error) {
	f, err := os.CreateTemp("", "gitleaks-app-*.json")
	if err != nil {
		return nil, "", err
	}
	_ = f.Close() // only the name is used: the tool writes the report
	defer os.Remove(f.Name())
	if _, err := run(ctx, in, "gitleaks", "dir", in.RepoDir, "--no-banner", "--exit-code", "0", "-f", "json", "-r", f.Name()); err != nil {
		return nil, "", err
	}
	b, _ := os.ReadFile(f.Name())
	fs, err := parseGitleaks(b)
	for i := range fs {
		fs[i].Tool, fs[i].Blocking, fs[i].Severity = "app-secrets", false, "HIGH"
		fs[i].Title = "secret committed in the application repository: rotate it and never reuse it in the deployment"
	}
	return fs, "", err
}
