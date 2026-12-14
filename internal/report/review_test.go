package report

import (
	"context"
	"encoding/json"
	"strings"
	"testing"

	"infra-pilot/internal/gates"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/prompts"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/tf"
)

type captureProvider struct {
	req   llm.Request
	reply string
}

func (c *captureProvider) Name() string { return "capture" }
func (c *captureProvider) Complete(_ context.Context, r llm.Request) (*llm.Response, error) {
	c.req = r
	return &llm.Response{JSON: json.RawMessage(c.reply)}, nil
}

const cleanReply = `{"risk_level":"low","summary":"s","key_changes":[],"concerns":[],"recommendation":"approve","rationale":"r"}`

// An empty findings section must say so explicitly: left blank, models raised ungrounded
// "were the scanners run?" concerns (EVALS.md, review grounding).
func TestRunReviewStatesEmptyFindingsAndControlStatus(t *testing.T) {
	s := &spec.Spec{Environment: "dev"}
	sum := &tf.Summary{ByType: map[string]int{"aws_lb": 1}}
	p := &captureProvider{reply: cleanReply}
	if _, _, err := RunReview(context.Background(), p, s, sum, &gates.Report{}); err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(p.req.Prompt, "No findings reported by the automated controls.") || strings.Contains(p.req.Prompt, "Controls run:") {
		t.Fatalf("empty findings not stated:\n%s", p.req.Prompt)
	}

	g := &gates.Report{Tools: []gates.ToolResult{{Tool: "tflint", Status: "passed"}, {Tool: "checkov", Status: "skipped"}},
		Findings: []gates.Finding{{Tool: "checkov", ID: "CKV_AWS_1", Title: "t", Resource: "aws_lb.web"}}}
	if _, _, err := RunReview(context.Background(), p, s, sum, g); err != nil {
		t.Fatal(err)
	}
	if strings.Contains(p.req.Prompt, "No findings reported") || !strings.Contains(p.req.Prompt, "Controls run: tflint (passed) checkov (skipped)") ||
		!strings.Contains(p.req.Prompt, "CKV_AWS_1") {
		t.Fatalf("findings or control status missing:\n%s", p.req.Prompt)
	}
}

// The review prompt must keep the grounding rule the review suite measures.
func TestReviewPromptRequiresGroundedConcerns(t *testing.T) {
	for _, want := range []string{"copied verbatim from the input", "Absence of evidence is not a finding", "`var.images`"} {
		if !strings.Contains(prompts.Review, want) {
			t.Errorf("review prompt lost %q", want)
		}
	}
}

func TestRunReviewBlockingOverridesAI(t *testing.T) {
	p := &captureProvider{reply: cleanReply}
	g := &gates.Report{Blocked: true, Findings: []gates.Finding{{Tool: "conftest", ID: "deny", Blocking: true}}}
	r, _, err := RunReview(context.Background(), p, &spec.Spec{Environment: "prod"}, &tf.Summary{}, g)
	if err != nil {
		t.Fatal(err)
	}
	if r.Recommendation != "do_not_approve" || r.Overridden == "" {
		t.Fatalf("%+v", r)
	}
}
