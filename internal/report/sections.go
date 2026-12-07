package report

// Deterministic review sections shared by review.md and review.html: the verdict line, how the
// environment differs from dev, the values a person must fill, repository evidence, what
// Terraform does not manage and the assumptions. Nothing here asks the AI: every line is derived
// from the gates, the environment profile and the reviewed spec. The contract is written down in
// skills/infra-review/REVIEW-TEMPLATE.md.

import (
	"fmt"
	"regexp"
	"sort"
	"strings"

	"infra-pilot/internal/config"
	"infra-pilot/internal/gates"
	"infra-pilot/internal/spec"
)

// Verdict decisions.
const (
	VerdictGo         = "GO"
	VerdictConditions = "GO WITH CONDITIONS"
	VerdictNoGo       = "NO-GO"
)

// Verdict is the one-line decision at the top of a review, with the reasons that produced it.
type Verdict struct {
	Decision string
	Reasons  []string
}

// Line renders the verdict for the review header, e.g. "GO WITH CONDITIONS: 3 accepted risks".
func (v Verdict) Line() string {
	if len(v.Reasons) == 0 {
		return v.Decision
	}
	return v.Decision + ": " + strings.Join(v.Reasons, "; ")
}

// Class is the badge colour of the decision (good | warn | bad).
func (v Verdict) Class() string {
	switch v.Decision {
	case VerdictGo:
		return "good"
	case VerdictNoGo:
		return "bad"
	}
	return "warn"
}

// ComputeVerdict derives the verdict deterministically:
//   - NO-GO when any finding is blocking, a control failed to run (status error/failed), the plan
//     is blocked, or the AI review recommends do_not_approve;
//   - GO WITH CONDITIONS when there are advisory findings, accepted risks (risk register), values a
//     person must fill, an AI recommendation of approve_with_caution, or the controls did not run;
//   - GO otherwise.
//
// The AI cannot lift a NO-GO: blocking findings and failed controls decide on their own.
func ComputeVerdict(g *gates.Report, r *Review, fill []FillValue) Verdict {
	var nogo, cond []string
	if g == nil {
		cond = append(cond, "automated controls did not run for this plan")
	} else {
		blocking, accepted, advisory := g.Counts()
		if blocking > 0 {
			nogo = append(nogo, plural(blocking, "blocking finding", "blocking findings"))
		}
		for _, t := range g.Tools {
			if t.Status == "error" || t.Status == "failed" {
				nogo = append(nogo, fmt.Sprintf("control %s failed to run", t.Tool))
			}
		}
		if g.Blocked && blocking == 0 {
			nogo = append(nogo, "the gates blocked the plan")
		}
		if advisory > 0 {
			cond = append(cond, plural(advisory, "advisory finding", "advisory findings"))
		}
		if accepted > 0 {
			cond = append(cond, plural(accepted, "accepted risk (risk register)", "accepted risks (risk register)"))
		}
	}
	if len(fill) > 0 {
		cond = append(cond, plural(len(fill), "value to fill by hand", "values to fill by hand"))
	}
	if r != nil {
		switch r.Recommendation {
		case "do_not_approve":
			nogo = append(nogo, "AI review recommends do not approve")
		case "approve_with_caution":
			cond = append(cond, "AI review recommends approve with caution")
		}
	}
	switch {
	case len(nogo) > 0:
		return Verdict{VerdictNoGo, nogo}
	case len(cond) > 0:
		return Verdict{VerdictConditions, cond}
	}
	return Verdict{Decision: VerdictGo}
}

func plural(n int, one, many string) string {
	if n == 1 {
		return "1 " + one
	}
	return fmt.Sprintf("%d %s", n, many)
}

// EnvDiffRow is one row of "How this environment differs from dev".
type EnvDiffRow struct {
	Setting, Dev, Env, Why string
}

// EnvDiff compares an environment profile with the dev profile, setting by setting. Rows are
// returned only for settings that differ; the reason names the environment-gate rule that
// enforces the value on the plan (internal/gates/env.go), so the reviewer can see it is checked
// by code, not by a prompt. dev against dev (or two equal profiles) gives no rows.
func EnvDiff(env string, dev, e config.Environment) []EnvDiffRow {
	var rows []EnvDiffRow
	add := func(setting, d, v, why string) {
		if d != v {
			rows = append(rows, EnvDiffRow{setting, d, v, why})
		}
	}
	onOff := func(b bool) string {
		if b {
			return "on"
		}
		return "off (module default)"
	}
	atLeast := func(n int, unit string) string {
		if n <= 0 {
			return "module default"
		}
		return fmt.Sprintf("at least %d%s", n, unit)
	}
	replicas := func(n int) string {
		if n <= 1 {
			return "1 (any)"
		}
		return fmt.Sprintf("at least %d", n)
	}
	nat := func(b bool) string {
		if b {
			return "one per availability zone"
		}
		return "one shared NAT gateway"
	}
	size := func(cpu, mem int) string {
		if cpu <= 0 && mem <= 0 {
			return "no floor (module default)"
		}
		return fmt.Sprintf("cpu >= %d, memory >= %d MiB", cpu, mem)
	}
	scaling := func(lo, hi int) string {
		if hi <= 0 {
			return "none (fixed task count)"
		}
		return fmt.Sprintf("%d to %d tasks", max(lo, 1), hi)
	}
	cdn := func(b bool) string {
		if b {
			return "HTTPS via CloudFront; ALB accepts only CloudFront"
		}
		return "load balancer directly (HTTP)"
	}
	add("NAT gateways (vpc-network nat_gateway_per_az)", nat(dev.NATGatewayPerAZ), nat(e.NATGatewayPerAZ),
		"ENV-005: a zone outage must not cut egress for the other zone")
	add("Application replicas (ecs-service desired_count)", replicas(dev.MinReplicas), replicas(e.MinReplicas),
		"ENV-004: survive one task or zone failure")
	add("Task size floor (cpu / memory)", size(dev.MinCPU, dev.MinMemory), size(e.MinCPU, e.MinMemory),
		"ENV-008: production-shaped sizing, valid Fargate pairs")
	add("RDS Multi-AZ (rds-database multi_az)", onOff(dev.DBMultiAZ), onOff(e.DBMultiAZ),
		"ENV-001: a standby in a second zone")
	add("Deletion protection (RDS, ALB)", onOff(dev.DeletionProtection), onOff(e.DeletionProtection),
		"ENV-002: data and entry point cannot be deleted by accident")
	add("RDS backup retention", atLeast(dev.BackupRetentionDays, " days"), atLeast(e.BackupRetentionDays, " days"),
		"ENV-003: point-in-time recovery window")
	add("CloudWatch log retention", atLeast(dev.LogRetentionDays, " days"), atLeast(e.LogRetentionDays, " days"),
		"ENV-006: logs kept for incident review")
	add("Public entry", cdn(dev.HTTPSViaCDN), cdn(e.HTTPSViaCDN),
		"ENV-007: viewers get HTTPS without a domain (real AWS only)")
	add("ECS service autoscaling", scaling(dev.AutoscalingMin, dev.AutoscalingMax), scaling(e.AutoscalingMin, e.AutoscalingMax),
		"ENV-009: absorb load without a redeploy (real AWS only)")
	add("RDS storage autoscaling", onOff(dev.DBStorageAutoscaling), onOff(e.DBStorageAutoscaling),
		"ENV-010: a full disk does not stop the database")
	return rows
}

// FillValue is a value a person must set by hand after the apply: a secret NAME and the exact
// command to set it. The value itself is never part of a review.
type FillValue struct {
	Name    string // secret name as the application sees it
	Secret  string // id of the secret in the cloud's secret store
	Command string // the exact command; it reads the value from the terminal, never from the review
	Why     string
}

// SecretID is the id the secrets module gives a spec secret: <app>/<env>/<name> on AWS
// (secretsmanager-secrets prefix "<app>/<environment>"), <app>-<env>-<name> on GCP.
func SecretID(cloud, app, env, name string) string {
	if cloud == "gcp" {
		return app + "-" + env + "-" + name
	}
	return app + "/" + env + "/" + name
}

// FillCommand is the exact command that stores a hand-filled secret value. The value is read
// silently from the terminal into a shell variable and the variable is unset afterwards, so it
// is never typed on the command line, never in shell history and never in a review.
func FillCommand(cloud, id string) string {
	if cloud == "gcp" {
		return fmt.Sprintf(`read -rs VALUE && printf '%%s' "$VALUE" | gcloud secrets versions add %s --data-file=- ; unset VALUE`, id)
	}
	return fmt.Sprintf(`read -rs VALUE && aws secretsmanager put-secret-value --secret-id %s --secret-string "$VALUE" ; unset VALUE`, id)
}

// ValuesToFill lists the secrets a person must fill: every `secret:<name>` reference in a
// service's secret_env that the spec does not generate (spec `secrets` are random, generated by
// Terraform, and `datastore:` references are wired from the datastore modules). extra are manual
// values the caller knows about (for example from a newer spec format); duplicates are dropped.
func ValuesToFill(s *spec.Spec, extra []FillValue) []FillValue {
	seen := map[string]bool{}
	var out []FillValue
	for _, f := range extra {
		if f.Name != "" && !seen[f.Name] {
			seen[f.Name] = true
			out = append(out, f)
		}
	}
	if s == nil {
		return out
	}
	generated := map[string]bool{}
	for _, x := range s.Secrets {
		generated[x.Name] = true
	}
	for _, sv := range s.Services {
		for _, e := range sv.SecretEnv {
			name, ok := strings.CutPrefix(e.Value, "secret:")
			if !ok || generated[name] || seen[name] {
				continue
			}
			seen[name] = true
			id := SecretID(s.Target.Cloud, s.App, s.Environment, name)
			out = append(out, FillValue{Name: name, Secret: id, Command: FillCommand(s.Target.Cloud, id),
				Why: fmt.Sprintf("service %s reads it as %s; it is not generated by Terraform", sv.Name, e.Name)})
		}
	}
	return out
}

// GeneratedSecrets lists the spec secrets Terraform generates (random values, stored in the
// cloud's secret store), so the review can say they need no hand-filled value.
func GeneratedSecrets(s *spec.Spec) []string {
	if s == nil {
		return nil
	}
	var out []string
	for _, x := range s.Secrets {
		out = append(out, x.Name)
	}
	sort.Strings(out)
	return out
}

// citeRx matches a repository citation path:line, e.g. app.js:131 or src/main/App.java:12. The
// extension must start with a letter so IP:port pairs (0.0.0.0:8000) are not citations.
var citeRx = regexp.MustCompile(`[A-Za-z0-9_][A-Za-z0-9_./-]*\.[A-Za-z][A-Za-z0-9]*:[0-9]+\b`)

// Evidence is a spec note that cites repository lines.
type Evidence struct {
	Citations []string
	Note      string
}

// RepoEvidence returns the spec notes that cite path:line in the repository, with the citations.
func RepoEvidence(s *spec.Spec) []Evidence {
	if s == nil {
		return nil
	}
	var out []Evidence
	for _, n := range s.Notes {
		cs := citeRx.FindAllString(n, -1)
		if len(cs) == 0 {
			continue
		}
		var uniq []string
		seen := map[string]bool{}
		for _, c := range cs {
			if !seen[c] {
				seen[c] = true
				uniq = append(uniq, c)
			}
		}
		out = append(out, Evidence{Citations: uniq, Note: oneLine(n)})
	}
	return out
}

// Assumptions returns the spec notes that state an assumption or a default that was not found
// in the repository.
func Assumptions(s *spec.Spec) []string {
	if s == nil {
		return nil
	}
	var out []string
	for _, n := range s.Notes {
		l := strings.ToLower(n)
		if strings.Contains(l, "assum") || strings.Contains(l, "not found") || strings.Contains(l, "comes only from") ||
			strings.Contains(l, "are defaults") || strings.Contains(l, "inferred") {
			out = append(out, strings.Join(strings.Fields(n), " "))
		}
	}
	return out
}

// NotManaged lists what this deployment needs that the Terraform plan does not create, each with
// who or what does it. Derived from the spec and the target; empty without a spec.
func NotManaged(s *spec.Spec, fill []FillValue) []string {
	if s == nil {
		return nil
	}
	var out []string
	var built, prebuilt, funcs []string
	for _, sv := range s.Services {
		switch {
		case sv.Function != nil:
			funcs = append(funcs, sv.Name)
		case sv.Build != nil:
			built = append(built, sv.Name)
		case sv.Image != "":
			prebuilt = append(prebuilt, sv.Name)
		}
	}
	if len(built) > 0 {
		out = append(out, fmt.Sprintf("Container images for %s: built and pushed by infra-pilot's build step before the plan (passed in as var.images), not by Terraform.", strings.Join(built, ", ")))
	}
	if len(prebuilt) > 0 {
		out = append(out, fmt.Sprintf("Prebuilt images for %s: pulled from their registry at deploy time; Terraform pins the reference, not the image.", strings.Join(prebuilt, ", ")))
	}
	if len(funcs) > 0 {
		out = append(out, fmt.Sprintf("Function packages for %s: zipped by infra-pilot's build step (var.function_packages), not by Terraform.", strings.Join(funcs, ", ")))
	}
	switch s.Target.Cloud {
	case "aws":
		out = append(out, "Terraform state bucket (S3, native lock file): created by infra-pilot before init, shared by all deployments; it is not in this plan and is not destroyed with it.")
	case "gcp":
		out = append(out, "Terraform state bucket (Cloud Storage): created by infra-pilot before init; it is not in this plan and is not destroyed with it.")
	}
	if len(fill) > 0 {
		out = append(out, fmt.Sprintf("Filling %s by hand after the apply (see Values to fill); Terraform creates the secret, never the value.", plural(len(fill), "secret value", "secret values")))
	}
	return out
}

// sectionsMarkdown renders the deterministic sections in Markdown (shared by review.md).
func sectionsMarkdown(b *strings.Builder, env string, diff []EnvDiffRow, fill []FillValue, generated []string, ev []Evidence, notManaged, assumptions []string) {
	w := func(f string, a ...any) { fmt.Fprintf(b, f, a...) }
	if env != "" && env != config.DefaultEnvironment {
		w("\n## How this environment differs from dev\n\n")
		if len(diff) == 0 {
			w("No profile setting differs from dev.\n")
		} else {
			w("| Setting | dev | %s | Why (enforced by) |\n|---|---|---|---|\n", env)
			for _, r := range diff {
				w("| %s | %s | %s | %s |\n", escCell(r.Setting), escCell(r.Dev), escCell(r.Env), escCell(r.Why))
			}
		}
	}
	w("\n## Values to fill\n\n")
	if len(fill) == 0 {
		w("None: no secret needs a hand-filled value.\n")
	} else {
		w("Names only; each command reads the value silently from your terminal. Never paste a value into a file, a review or a chat.\n\n")
		w("| Secret | Command | Why |\n|---|---|---|\n")
		for _, f := range fill {
			w("| `%s` | `%s` | %s |\n", f.Name, escCell(f.Command), escCell(f.Why))
		}
	}
	if len(generated) > 0 {
		w("\nGenerated by Terraform (random, stored in the secret store; nothing to fill): %s.\n", "`"+strings.Join(generated, "`, `")+"`")
	}
	if len(ev) > 0 {
		w("\n## Repo evidence\n\n")
		for _, e := range ev {
			w("- `%s`: %s\n", strings.Join(e.Citations, "`, `"), e.Note)
		}
	}
	if len(notManaged) > 0 {
		w("\n## Not managed by Terraform\n\n")
		for _, n := range notManaged {
			w("- %s\n", n)
		}
	}
	if len(assumptions) > 0 {
		w("\n## Assumptions\n\n")
		for _, a := range assumptions {
			w("- %s\n", a)
		}
	}
}
