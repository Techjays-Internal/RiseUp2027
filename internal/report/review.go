package report

// The AI risk review of a plan and the Markdown review document shown before approval.

import (
	"context"
	"encoding/json"
	"fmt"
	"strings"

	"gopkg.in/yaml.v3"

	"infra-pilot/internal/config"
	"infra-pilot/internal/gates"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/prompts"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/tf"
)

// ReviewConcern is one concern raised by the AI risk review.
type ReviewConcern struct {
	Severity       string `json:"severity"`
	Area           string `json:"area"`
	Issue          string `json:"issue"`
	Recommendation string `json:"recommendation"`
}

// Review is the AI risk review of a plan.
type Review struct {
	RiskLevel      string          `json:"risk_level"`
	Summary        string          `json:"summary"`
	KeyChanges     []string        `json:"key_changes"`
	Concerns       []ReviewConcern `json:"concerns"`
	Recommendation string          `json:"recommendation"`
	Rationale      string          `json:"rationale"`
	Overridden     string          `json:"overridden,omitempty"`
}

var reviewSchema = json.RawMessage(`{
 "type":"object","additionalProperties":false,
 "required":["risk_level","summary","key_changes","concerns","recommendation","rationale"],
 "properties":{
  "risk_level":{"type":"string","enum":["low","medium","high"]},
  "summary":{"type":"string"},
  "key_changes":{"type":"array","items":{"type":"string"}},
  "concerns":{"type":"array","items":{"type":"object","additionalProperties":false,
    "required":["severity","area","issue","recommendation"],
    "properties":{"severity":{"type":"string","enum":["low","medium","high"]},"area":{"type":"string"},
      "issue":{"type":"string"},"recommendation":{"type":"string"}}}},
  "recommendation":{"type":"string","enum":["approve","approve_with_caution","do_not_approve"]},
  "rationale":{"type":"string"}}}`)

// RunReview asks the AI for a risk report. Deterministic rules override the AI: any
// blocking finding forces do_not_approve.
func RunReview(ctx context.Context, p llm.Provider, s *spec.Spec, sum *tf.Summary, g *gates.Report) (*Review, *llm.Response, error) {
	specYAML, _ := yaml.Marshal(s)
	var fb strings.Builder
	for _, f := range g.Findings {
		state := "advisory"
		if f.Blocking {
			state = "BLOCKING"
		} else if f.Accepted != "" {
			state = "accepted"
		} else if f.Verified != "" {
			state = "verified false positive: " + f.Verified
		}
		fmt.Fprintf(&fb, "- [%s] %s %s (%s) %s: %s\n", state, f.Tool, f.ID, f.Severity, f.Resource, f.Title)
	}
	if len(g.Findings) == 0 {
		// An empty section reads as "unknown"; models then raise ungrounded meta-concerns
		// about whether the controls ran. Say it explicitly, with the per-control status.
		fb.WriteString("No findings reported by the automated controls.\n")
	}
	if len(g.Tools) > 0 {
		fb.WriteString("Controls run:")
		for _, t := range g.Tools {
			fmt.Fprintf(&fb, " %s (%s)", t.Tool, t.Status)
		}
		fb.WriteString("\n")
	}
	prompt := fmt.Sprintf("Environment: %s\n\n## Deployment specification\n```yaml\n%s```\n\n## Plan summary\n```\n%s```\n\n## Control findings\n%s",
		s.Environment, specYAML, sum.Text(), fb.String())
	resp, err := p.Complete(ctx, llm.Request{System: prompts.Review, Prompt: prompt, Schema: reviewSchema, MaxTokens: 16000, Effort: "medium"})
	if err != nil {
		return nil, nil, err
	}
	r := &Review{}
	if err := llm.Decode(resp, r); err != nil {
		return nil, resp, err
	}
	if g.Blocked && r.Recommendation != "do_not_approve" {
		r.Overridden = fmt.Sprintf("AI recommended %q; overridden because blocking findings exist", r.Recommendation)
		r.Recommendation = "do_not_approve"
	}
	return r, resp, nil
}

// ReviewContext is the optional context of a review document: the dev and environment
// profiles (for "How this environment differs from dev") and manual values the caller knows
// about. A nil profile falls back to the built-in profile of that name.
type ReviewContext struct {
	Dev, Env *config.Environment
	Fill     []FillValue
}

// profiles resolves the dev and environment profiles.
func (rc ReviewContext) profiles(env string) (dev, e config.Environment) {
	dev = config.BuiltinEnvironments[config.DefaultEnvironment]
	if rc.Dev != nil {
		dev = *rc.Dev
	}
	e = config.BuiltinEnvironments[env]
	if rc.Env != nil {
		e = *rc.Env
	}
	return dev, e
}

// ReviewMarkdown renders the full pre-approval review (contract: skills/infra-review/REVIEW-TEMPLATE.md).
func ReviewMarkdown(app, env, runID string, s *spec.Spec, sum *tf.Summary, g *gates.Report, r *Review, fingerprint string, rc ReviewContext) string {
	var b strings.Builder
	w := func(f string, a ...any) { fmt.Fprintf(&b, f, a...) }
	fill := ValuesToFill(s, rc.Fill)
	w("# Deployment review: %s (%s)\n\n", app, env)
	w("**Verdict: %s**\n\n", ComputeVerdict(g, r, fill).Line())
	w("| | |\n|---|---|\n| Run | `%s` |\n| Target | %s / %s |\n| Plan fingerprint | `%s` |\n", runID, s.Target.Cloud, s.Target.Runtime, shortFingerprint(fingerprint))
	if g.MonthlyCost != "" {
		w("| Estimated cost | %s |\n", g.MonthlyCost)
	}
	w("\n## Plan\n\n```\n%s```\n", sum.Text())
	blocking, accepted, advisory := g.Counts()
	w("\n## Automated controls\n\n| Control | Result | Findings |\n|---|---|---|\n")
	for _, t := range g.Tools {
		w("| %s | %s | %d |\n", t.Tool, t.Status, t.Findings)
	}
	w("\n**Blocking: %d · Accepted (risk register): %d · Verified false positive: %d · Advisory: %d**\n", blocking, accepted, g.VerifiedCount(), advisory)
	if blocking > 0 {
		w("\n### Blocking findings\n\n")
		for _, f := range g.Findings {
			if f.Blocking {
				w("- **%s %s** %s: %s\n", f.Tool, f.ID, f.Resource, f.Title)
			}
		}
	}
	if r != nil {
		w("\n## AI risk review\n\n**Risk: %s · Recommendation: %s**\n\n%s\n", r.RiskLevel, strings.ReplaceAll(r.Recommendation, "_", " "), r.Summary)
		if r.Overridden != "" {
			w("\n> %s\n", r.Overridden)
		}
		if len(r.KeyChanges) > 0 {
			w("\n**Key changes**\n\n")
			for _, k := range r.KeyChanges {
				w("- %s\n", k)
			}
		}
		if len(r.Concerns) > 0 {
			w("\n**Concerns**\n\n| Severity | Area | Issue | Recommendation |\n|---|---|---|---|\n")
			for _, c := range r.Concerns {
				w("| %s | %s | %s | %s |\n", c.Severity, c.Area, escCell(c.Issue), escCell(c.Recommendation))
			}
		}
		w("\n_Rationale:_ %s\n", r.Rationale)
	}
	var diff []EnvDiffRow
	if env != "" && env != config.DefaultEnvironment {
		dev, e := rc.profiles(env)
		diff = EnvDiff(env, dev, e)
	}
	sectionsMarkdown(&b, env, diff, fill, GeneratedSecrets(s), RepoEvidence(s), NotManaged(s, fill), Assumptions(s))
	return b.String()
}

func shortFingerprint(s string) string {
	if len(s) > 16 {
		return s[:16]
	}
	return s
}

func escCell(s string) string { return strings.ReplaceAll(s, "|", "\\|") }
