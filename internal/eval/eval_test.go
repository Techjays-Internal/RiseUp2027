package eval

import (
	"archive/zip"
	"context"
	"encoding/json"
	"os"
	"testing"

	"infra-pilot/internal/llm"
	"infra-pilot/internal/prompts"
	"infra-pilot/internal/spec"
)

type fakeProvider struct{ replies []string }

func (f *fakeProvider) Name() string { return "fake" }
func (f *fakeProvider) Complete(context.Context, llm.Request) (*llm.Response, error) {
	r := f.replies[0]
	f.replies = f.replies[1:]
	return &llm.Response{JSON: json.RawMessage(r), InputTokens: 10, OutputTokens: 5, CostUSD: 0.01}, nil
}

func TestRecorderCountsRepairsAndGrounding(t *testing.T) {
	rec := &recorder{p: &fakeProvider{replies: []string{`{"cloud":"aws"}`, `{"main_tf":"","needs":[{"kind":"module"}]}`, `{"main_tf":"x"}`, `{"main_tf":"y"}`}}}
	ctx := context.Background()
	rec.setStage("target")
	_, _ = rec.Complete(ctx, llm.Request{System: "choose"})
	rec.setStage("generate")
	_, _ = rec.Complete(ctx, llm.Request{System: "gen"})
	_, _ = rec.Complete(ctx, llm.Request{System: "gen"})
	_, _ = rec.Complete(ctx, llm.Request{System: prompts.Repair + "\n\n# Original", Prompt: "spec\n## Errors to fix\n- main.tf line 3: bad source\n- main.tf:9: error: Unsupported argument. x\n"})
	if rec.repairs != 1 || rec.grounding != 1 || len(rec.problems) != 2 {
		t.Fatalf("repairs=%d grounding=%d problems=%q", rec.repairs, rec.grounding, rec.problems)
	}
	if u := rec.stageUsage("generate"); u.Calls != 3 || u.InputTokens != 30 {
		t.Fatalf("generate usage %+v", u)
	}
	if u := rec.total(); u.Calls != 4 || u.OutputTokens != 20 {
		t.Fatalf("total %+v", u)
	}
}

func TestErrorsToFix(t *testing.T) {
	if got := errorsToFix("no section"); got != nil {
		t.Fatalf("%q", got)
	}
	got := errorsToFix("x\n## Errors to fix\n- a\n- b two\n")
	if len(got) != 2 || got[0] != "a" || got[1] != "b two" {
		t.Fatalf("%q", got)
	}
}

func TestPlaceholderVars(t *testing.T) {
	s := &spec.Spec{App: "eval-x", Target: spec.Target{Runtime: "serverless-container"}, Services: []spec.Service{
		{Name: "web", Build: &spec.Build{Context: "."}},
		{Name: "redis-proxy", Image: "nginx:1"},
		{Name: "create", Runtime: "function", Function: &spec.Function{Handler: "h.create"}},
	}}
	dir := t.TempDir()
	vf, err := placeholderVars(s, dir)
	if err != nil {
		t.Fatal(err)
	}
	b, _ := os.ReadFile(vf)
	var v struct {
		Images   map[string]string `json:"images"`
		Packages map[string]string `json:"function_packages"`
	}
	if err := json.Unmarshal(b, &v); err != nil {
		t.Fatal(err)
	}
	if len(v.Images) != 1 || v.Images["web"] == "" || len(v.Packages) != 1 {
		t.Fatalf("%s", b)
	}
	if _, err := zip.OpenReader(v.Packages["create"]); err != nil {
		t.Fatalf("package is not a zip: %v", err)
	}
}
