package report

import (
	"fmt"
	"io"
	"os"
	"os/exec"
	"sort"
	"strings"

	"infra-pilot/internal/gates"
)

// Sections available in the terminal view.
var Sections = []string{"summary", "plan", "controls", "review", "code", "spec"}

// Text renders one section ("all" for every section) for the terminal.
func Text(in Input, section string) (string, error) {
	v, err := in.view()
	if err != nil {
		return "", err
	}
	if section == "all" {
		var parts []string
		for _, s := range Sections {
			t, _ := textSection(v, s)
			parts = append(parts, t)
		}
		return strings.Join(parts, "\n"), nil
	}
	return textSection(v, section)
}

func textSection(v view, section string) (string, error) {
	var b strings.Builder
	w := func(f string, a ...any) { fmt.Fprintf(&b, f, a...) }
	head := func(t string) { w("\n%s\n%s\n", strings.ToUpper(t), strings.Repeat("=", len(t))) }
	switch section {
	case "summary":
		head("Summary")
		w("App: %s   Environment: %s   Target: %s\nRun: %s (%s)   Status: %s\n", v.App, v.Environment, v.Target, v.RunID, v.Kind, v.Status)
		w("Plan: %d create, %d update, %d replace, %d delete\n", v.Counts["create"], v.Counts["update"], v.Counts["replace"], v.Counts["delete"])
		w("Controls: %d blocking, %d accepted (register), %d verified false positive, %d advisory\n", len(v.Blocking), len(v.Accepted), len(v.Verified), len(v.Advisory))
		if v.Review != nil {
			w("AI review: %s (risk %s)\n%s\n", strings.ReplaceAll(v.Review.Recommendation, "_", " "), v.Review.RiskLevel, v.Review.Summary)
		}
		if v.Summary != nil && len(v.Summary.Risky) > 0 {
			w("Destructive changes:\n")
			for _, c := range v.Summary.Risky {
				w("  %s %v\n", c.Address, c.Actions)
			}
		}
		w("Verdict: %s\n", v.Verdict.Line())
		if len(v.FillValues) > 0 {
			w("Values to fill (names only):\n")
			for _, f := range v.FillValues {
				w("  %s: %s\n", f.Name, f.Command)
			}
		}
		if len(v.EnvDiff) > 0 {
			w("Differs from dev:\n")
			for _, r := range v.EnvDiff {
				w("  %s: %s -> %s (%s)\n", r.Setting, r.Dev, r.Env, r.Why)
			}
		}
		w("Fingerprint: %s\n", v.Fingerprint)
	case "plan":
		head("Plan")
		if v.PlanText != "" {
			b.WriteString(v.PlanText)
			break
		}
		for _, g := range v.Groups {
			w("\n[%s] %s (%d)\n", g.Action, g.Module, len(g.Changes))
			for _, c := range g.Changes {
				w("  %s\n", c.Address)
				for _, a := range c.Attrs {
					val := a.After
					if c.Action == "delete" {
						val = a.Before
					} else if c.Action != "create" {
						val = a.Before + " -> " + a.After
					}
					w("      %-28s %s\n", a.Name, oneLine(val))
				}
			}
		}
	case "controls":
		head("Controls")
		if v.Gates == nil {
			w("Controls did not run.\n")
			break
		}
		for _, t := range v.Gates.Tools {
			w("  %-10s %-9s %d finding(s) %s\n", t.Tool, t.Status, t.Findings, t.Detail)
		}
		list := func(title string, fs []gates.Finding, reason bool) {
			w("\n%s (%d)\n", title, len(fs))
			for _, f := range fs {
				w("  %-8s %-14s %-8s %s: %s\n", f.Tool, f.ID, f.Severity, f.Resource, f.Title)
				if reason && f.Accepted != "" {
					w("           accepted: %s\n", f.Accepted)
				}
				if reason && f.Verified != "" {
					w("           %s\n", f.Verified)
				}
				if f.AcceptanceExpired != "" {
					w("           register entry expired: %s\n", f.AcceptanceExpired)
				}
			}
		}
		list("BLOCKING", v.Blocking, false)
		list("Accepted by risk register", v.Accepted, true)
		if len(v.Verified) > 0 {
			list("Verified false positives (plan evidence)", v.Verified, true)
		}
		list("Advisory", v.Advisory, false)
	case "review":
		head("AI review")
		if v.Review == nil {
			w("No AI review.\n")
			break
		}
		r := v.Review
		w("Recommendation: %s   Risk: %s\n%s\n", strings.ReplaceAll(r.Recommendation, "_", " "), r.RiskLevel, r.Summary)
		if r.Overridden != "" {
			w("%s\n", r.Overridden)
		}
		for _, k := range r.KeyChanges {
			w("  - %s\n", k)
		}
		w("\nConcerns:\n")
		for _, c := range r.Concerns {
			w("  [%s] %s: %s\n        -> %s\n", c.Severity, c.Area, c.Issue, c.Recommendation)
		}
		w("\nRationale: %s\n", r.Rationale)
		if len(v.Remediations) > 0 {
			w("\nSelf-remediation attempts:\n")
			for _, a := range v.Remediations {
				w("  #%d %s: %s (%s)\n", a.N, a.Trigger, a.Result, strings.Join(a.Notes, "; "))
			}
		}
	case "code":
		head("Terraform code")
		for _, f := range v.TerraformFiles {
			w("\n--- %s ---\n", f.Name)
			for i, l := range strings.Split(strings.TrimRight(f.Content, "\n"), "\n") {
				w("%4d  %s\n", i+1, l)
			}
		}
	case "spec":
		head("Deployment spec (deploy.yaml)")
		b.WriteString(v.SpecYAML)
	default:
		return "", fmt.Errorf("unknown section %q (use %s or all)", section, strings.Join(Sections, ", "))
	}
	return b.String(), nil
}

func oneLine(s string) string {
	s = strings.Join(strings.Fields(s), " ")
	if len(s) > 140 {
		return s[:140] + "…"
	}
	return s
}

// Concern is one AI review concern, without formatting.
type Concern struct{ Severity, Area, Issue string }

// Concerns returns up to n concerns, most severe first (issue text on one line).
func Concerns(in Input, n int) []Concern {
	if in.Review == nil {
		return nil
	}
	rank := map[string]int{"high": 0, "medium": 1, "low": 2}
	var cs []Concern
	for _, c := range in.Review.Concerns {
		cs = append(cs, Concern{Severity: c.Severity, Area: c.Area, Issue: strings.Join(strings.Fields(c.Issue), " ")})
	}
	sort.SliceStable(cs, func(i, j int) bool { return rank[cs[i].Severity] < rank[cs[j].Severity] })
	if len(cs) > n {
		cs = cs[:n]
	}
	return cs
}

// Page shows content through `less -R` when out is an interactive terminal, else writes it.
func Page(content string, out io.Writer, interactive bool) error {
	if interactive {
		if _, err := exec.LookPath("less"); err == nil {
			cmd := exec.Command("less", "-R", "-F", "-X")
			cmd.Stdin = strings.NewReader(content)
			cmd.Stdout, cmd.Stderr = os.Stdout, os.Stderr
			return cmd.Run()
		}
	}
	_, err := io.WriteString(out, content)
	return err
}
