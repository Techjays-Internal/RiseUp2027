package generate

import (
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"

	"infra-pilot/internal/config"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/spec"
)

func TestTiersSummary(t *testing.T) {
	main := okTF + `
module "alb" {
  source  = "terraform-aws-modules/alb/aws"
  version = "10.5.1"
}`
	got := Tiers(main, `resource "aws_lb" "custom_public" {}`, []string{"terraform-aws-modules/"})
	if len(got) != 2 || !strings.Contains(got[0], "terraform-aws-modules/alb/aws@10.5.1") || !strings.Contains(got[1], "aws_lb.custom_public") {
		t.Errorf("Tiers = %v", got)
	}
}

// ---- two-step generation with a fake provider and grounder

type scripted struct {
	replies []string
	prompts []string
}

func (s *scripted) Name() string { return "fake" }

func (s *scripted) Complete(_ context.Context, r llm.Request) (*llm.Response, error) {
	s.prompts = append(s.prompts, r.Prompt)
	out := s.replies[0]
	s.replies = s.replies[1:]
	return &llm.Response{JSON: json.RawMessage(out), Provider: "fake"}, nil
}

type fakeGrounder struct{ modules, resources []string }

func (f *fakeGrounder) Module(_ context.Context, ref string) (string, string, error) {
	f.modules = append(f.modules, ref)
	return "## Registry module " + ref + " (version 10.5.1)\nUse exactly: version = \"10.5.1\"\n", "10.5.1", nil
}

func (f *fakeGrounder) Resources(_ context.Context, types []string) (string, []string, error) {
	f.resources = append(f.resources, types...)
	return "## Resource aws_lb\n- `name` string (optional)\n", []string{"aws_made_up"}, nil
}

func projectConfig(t *testing.T) *config.Config {
	_, file, _, _ := runtime.Caller(0)
	c, err := config.Load(filepath.Join(filepath.Dir(file), "..", "..", config.FileName))
	if err != nil {
		t.Fatal(err)
	}
	return c
}

func reply(t *testing.T, g generated) string {
	if g.Needs == nil {
		g.Needs = []Need{}
	}
	if g.Notes == nil {
		g.Notes = []string{}
	}
	b, err := json.Marshal(g)
	if err != nil {
		t.Fatal(err)
	}
	return string(b)
}

func TestTwoStepGeneration(t *testing.T) {
	c := projectConfig(t)
	s := &spec.Spec{App: "shop", Environment: "dev", Target: spec.Target{Cloud: "aws", Runtime: "serverless-container"}}
	final := okTF + "\nmodule \"alb\" {\n  source  = \"terraform-aws-modules/alb/aws\"\n  version = \"10.5.1\"\n}\n"
	p := &scripted{replies: []string{
		// Step 1: ask for interfaces, including one that is not allowlisted.
		reply(t, generated{Needs: []Need{
			{Kind: "registry", Ref: "terraform-aws-modules/alb/aws", Reason: "public ingress"},
			{Kind: "registry", Ref: "cloudposse/alb/aws", Reason: "alternative"},
			{Kind: "resource", Ref: "aws_lb", Reason: "fallback"},
			{Kind: "resource", Ref: "aws_made_up", Reason: "test"},
		}}),
		// Step 2: write code against the grounded interfaces.
		reply(t, generated{MainTF: final, Notes: []string{"used the ALB registry module"}}),
	}}
	g := &fakeGrounder{}
	var installed []Files
	install := func(_ context.Context, f Files) ([]string, error) { installed = append(installed, f); return nil, nil }

	notes, usage, err := generateLoop(context.Background(), p, c, s, g, install)
	if err != nil {
		t.Fatal(err)
	}
	if len(usage) != 2 || len(installed) != 1 {
		t.Fatalf("want 2 AI calls and 1 install, got %d and %d", len(usage), len(installed))
	}
	if len(g.modules) != 1 || g.modules[0] != "terraform-aws-modules/alb/aws" {
		t.Errorf("only the allowlisted module may be fetched, got %v", g.modules)
	}
	second := p.prompts[1]
	for _, want := range []string{"Grounded interfaces", `version = "10.5.1"`, "NOT ALLOWED: registry module cloudposse/alb/aws", "## Resource aws_lb", "UNKNOWN resource types (not in the pinned provider): aws_made_up"} {
		if !strings.Contains(second, want) {
			t.Errorf("second prompt missing %q", want)
		}
	}
	joined := strings.Join(notes, "\n")
	if !strings.Contains(joined, "Tier 2 (registry, pinned): terraform-aws-modules/alb/aws@10.5.1") {
		t.Errorf("notes must record the tier used: %v", notes)
	}
}

func TestLibraryOnlyIsOneCall(t *testing.T) {
	c := projectConfig(t)
	s := &spec.Spec{App: "shop", Environment: "dev", Target: spec.Target{Cloud: "aws", Runtime: "serverless-container"}}
	p := &scripted{replies: []string{reply(t, generated{MainTF: okTF})}}
	_, usage, err := generateLoop(context.Background(), p, c, s, &fakeGrounder{}, func(context.Context, Files) ([]string, error) { return nil, nil })
	if err != nil || len(usage) != 1 {
		t.Fatalf("library-only generation should take one call: %d %v", len(usage), err)
	}
	if !strings.Contains(p.prompts[0], "Deployment specification") {
		t.Error("prompt must include the spec")
	}
}

func TestGroundingRoundsAreBounded(t *testing.T) {
	c := projectConfig(t)
	s := &spec.Spec{App: "shop", Environment: "dev", Target: spec.Target{Cloud: "aws", Runtime: "serverless-container"}}
	var replies []string
	for i := 0; i < 5; i++ {
		replies = append(replies, reply(t, generated{Needs: []Need{{Kind: "resource", Ref: "aws_lb_" + string(rune('a'+i)), Reason: "x"}}}))
	}
	p := &scripted{replies: replies}
	_, _, err := generateLoop(context.Background(), p, c, s, &fakeGrounder{}, func(context.Context, Files) ([]string, error) { return nil, nil })
	if err == nil || !strings.Contains(err.Error(), "requesting interfaces") {
		t.Fatalf("endless interface requests must stop, got %v", err)
	}
}

func TestLibraryRelResolvesSymlinks(t *testing.T) {
	base := t.TempDir()
	lib := filepath.Join(base, "repo")
	work := filepath.Join(base, "work", "tf")
	if err := os.MkdirAll(filepath.Join(lib, "modules"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.MkdirAll(work, 0o755); err != nil {
		t.Fatal(err)
	}
	link := filepath.Join(base, "link")
	if err := os.Symlink(filepath.Join(base, "work"), link); err != nil {
		t.Skip("symlinks unavailable")
	}
	rel, err := LibraryRel(filepath.Join(link, "tf"), lib)
	if err != nil {
		t.Fatal(err)
	}
	if got := filepath.Clean(filepath.Join(work, rel)); got != filepath.Join(mustReal(t, lib), "modules") && got != filepath.Join(lib, "modules") {
		t.Fatalf("relative path %q from the symlinked dir does not reach the library (got %s)", rel, got)
	}
}

func mustReal(t *testing.T, p string) string {
	r, err := filepath.EvalSymlinks(p)
	if err != nil {
		t.Fatal(err)
	}
	return r
}
