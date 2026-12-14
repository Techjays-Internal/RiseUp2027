package build

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/scan"
	"infra-pilot/internal/spec"
)

// fakeLLM returns a fixed Dockerfile and records the prompts it received.
type fakeLLM struct{ prompts []string }

func (f *fakeLLM) Name() string { return "fake" }
func (f *fakeLLM) Complete(_ context.Context, r llm.Request) (*llm.Response, error) {
	f.prompts = append(f.prompts, r.Prompt)
	out, _ := json.Marshal(map[string]any{
		"dockerfile":    "FROM node:24-alpine\nWORKDIR /app\nCOPY . .\nUSER node\nCMD [\"node\",\"app.js\"]",
		"dockerignore":  ".git\nnode_modules\n.env",
		"port":          3000,
		"start_command": "node app.js",
		"notes":         []string{"assumes no asset build"},
	})
	return &llm.Response{JSON: out}, nil
}

// fakeRunner simulates aws/docker/trivy. trivyHigh and buildFails control failures.
type fakeRunner struct {
	trivyHigh  int // number of scans that report a HIGH finding
	buildFails int // number of docker builds that fail
	builds     int
	scans      int
}

func (r *fakeRunner) run(_ context.Context, c execx.Cmd) (execx.Result, error) {
	switch {
	case c.Name == "trivy":
		r.scans++
		if r.scans <= r.trivyHigh {
			return execx.Result{Stdout: `{"Results":[{"Misconfigurations":[{"ID":"DS-0002","Title":"Image user should not be root","Severity":"HIGH","Status":"FAIL","Resolution":"Add USER"}]}]}`}, nil
		}
		return execx.Result{Stdout: `{"Results":[]}`}, nil
	case c.Name == "docker" && c.Args[0] == "build":
		r.builds++
		if r.builds <= r.buildFails {
			return execx.Result{Stderr: "step 3/5: npm ERR! missing script: build"}, errors.New("exit 1")
		}
	case c.Name == "docker" && c.Args[0] == "image":
		return execx.Result{Stdout: "sha256:0123456789abcdef0123\n"}, nil
	}
	return execx.Result{}, nil
}

func setup(t *testing.T, r *fakeRunner) (*Builder, *fakeLLM, *spec.Spec, string) {
	t.Helper()
	repo, deploy := t.TempDir(), t.TempDir()
	os.WriteFile(filepath.Join(repo, "package.json"), []byte(`{"name":"x","dependencies":{"express":"5"}}`), 0o644)
	os.WriteFile(filepath.Join(repo, "app.js"), []byte("require('express')().listen(process.env.PORT || 3000)\n"), 0o644)
	os.WriteFile(filepath.Join(repo, ".env"), []byte("SECRET=never-sent\n"), 0o644)
	prof := &scan.Profile{Services: []scan.Service{{Name: "web", Origin: "source", BuildCtx: ".",
		Source: &scan.SourceInfo{Language: "javascript", Framework: "express", Manifests: []string{"package.json"}, Entry: "app.js"}}}}
	f := &fakeLLM{}
	b := &Builder{Cfg: &config.Config{Targets: config.Targets{AWS: config.AWSTarget{Emulator: true, Endpoint: "http://localhost:4566", AccountID: "000000000000", Region: "us-east-1"}}},
		RepoDir: repo, DeployDir: deploy, Profile: prof, LLM: f, Run: r.run}
	s := &spec.Spec{App: "demo", Services: []spec.Service{{Name: "web", Port: 3000, Build: &spec.Build{Context: ".", Generate: true}}}}
	return b, f, s, repo
}

func TestGeneratedDockerfileLivesOutsideRepo(t *testing.T) {
	r := &fakeRunner{}
	b, _, s, repo := setup(t, r)
	imgs, err := b.Build(context.Background(), s)
	if err != nil {
		t.Fatal(err)
	}
	want := filepath.Join(b.DeployDir, "build", "web", "Dockerfile")
	if imgs[0].Dockerfile != want || !imgs[0].Generated || imgs[0].Attempts != 1 {
		t.Fatalf("image = %+v", imgs[0])
	}
	if _, err := os.Stat(want + ".dockerignore"); err != nil {
		t.Error("dockerignore must be written next to the generated Dockerfile")
	}
	if _, err := os.Stat(filepath.Join(repo, "Dockerfile")); err == nil {
		t.Error("nothing may be written into the repository")
	}
}

func TestScannerBlockFeedsBackAndRetries(t *testing.T) {
	r := &fakeRunner{trivyHigh: 1}
	b, f, s, _ := setup(t, r)
	if _, err := b.Build(context.Background(), s); err != nil {
		t.Fatal(err)
	}
	if len(f.prompts) != 2 || r.builds != 1 {
		t.Fatalf("want 2 generations and 1 build, got %d / %d", len(f.prompts), r.builds)
	}
	if !strings.Contains(f.prompts[1], "DS-0002") || !strings.Contains(f.prompts[1], "Previous Dockerfile") {
		t.Error("retry prompt must contain the scanner finding and the previous Dockerfile")
	}
}

func TestBuildFailureFeedsLogAndIsBounded(t *testing.T) {
	r := &fakeRunner{buildFails: 99}
	b, f, s, _ := setup(t, r)
	_, err := b.Build(context.Background(), s)
	if err == nil || !strings.Contains(err.Error(), "after 3 attempts") {
		t.Fatalf("want bounded failure after 3 attempts, got %v", err)
	}
	if len(f.prompts) != 3 || r.builds != 3 {
		t.Fatalf("want 3 generations and 3 builds, got %d / %d", len(f.prompts), r.builds)
	}
	if !strings.Contains(f.prompts[1], "missing script: build") {
		t.Error("retry prompt must contain the build log")
	}
}

func TestExistingGeneratedDockerfileIsReused(t *testing.T) {
	r := &fakeRunner{}
	b, f, s, _ := setup(t, r)
	dir := GeneratedDir(b.DeployDir, "web")
	os.MkdirAll(dir, 0o755)
	os.WriteFile(filepath.Join(dir, "Dockerfile"), []byte("FROM node:24-alpine\nUSER node\n"), 0o644)
	if _, err := b.Build(context.Background(), s); err != nil {
		t.Fatal(err)
	}
	if len(f.prompts) != 0 {
		t.Fatal("a working generated Dockerfile must be reused without calling the AI")
	}
}

func TestDockerfilePromptAssembly(t *testing.T) {
	_, _, s, repo := setup(t, &fakeRunner{})
	long := strings.Repeat("// line\n", 500)
	os.WriteFile(filepath.Join(repo, "app.js"), []byte(long), 0o644)
	src := &scan.Service{Name: "web", Origin: "source", Source: &scan.SourceInfo{Language: "javascript", Manifests: []string{"package.json"}, Entry: "app.js"}}
	p, err := DockerfilePrompt(s.Services[0], src, repo, "", "")
	if err != nil {
		t.Fatal(err)
	}
	for _, want := range []string{"## File: package.json", "## File: app.js", "more lines)", "Build context: ."} {
		if !strings.Contains(p, want) {
			t.Errorf("prompt missing %q", want)
		}
	}
	if strings.Count(p, "// line") > maxFileLines {
		t.Error("files must be truncated to maxFileLines")
	}
	if strings.Contains(p, "never-sent") || strings.Contains(p, ".env\n") {
		t.Error(".env must never appear in the prompt")
	}
}

func TestParseTrivyDockerfileOnlyBlocksHighCritical(t *testing.T) {
	raw := []byte(`{"Results":[{"Misconfigurations":[
	 {"ID":"DS-0001","Severity":"MEDIUM","Status":"FAIL"},
	 {"ID":"DS-0002","Severity":"HIGH","Status":"FAIL"},
	 {"ID":"DS-0029","Severity":"HIGH","Status":"PASS"},
	 {"ID":"DS-0031","Severity":"CRITICAL","Status":"FAIL"}]}]}`)
	fs, err := ParseTrivyDockerfile(raw)
	if err != nil {
		t.Fatal(err)
	}
	if len(fs) != 2 || !strings.HasPrefix(fs[0], "DS-0002") || !strings.HasPrefix(fs[1], "DS-0031") {
		t.Fatalf("findings = %v", fs)
	}
}

func TestBuildArgsPassed(t *testing.T) {
	var got []string
	r := &fakeRunner{}
	b, _, s, _ := setup(t, r)
	b.Run = func(ctx context.Context, c execx.Cmd) (execx.Result, error) {
		if c.Name == "docker" && c.Args[0] == "build" {
			got = c.Args
		}
		return r.run(ctx, c)
	}
	s.Services[0].Build.Args = []spec.EnvVar{{Name: "A", Value: "1"}, {Name: "NEXT_PUBLIC_API_URL", Value: "/api/v1"}}
	if _, err := b.Build(context.Background(), s); err != nil {
		t.Fatal(err)
	}
	joined := strings.Join(got, " ")
	if !strings.Contains(joined, "--build-arg A=1 --build-arg NEXT_PUBLIC_API_URL=/api/v1 ") || got[len(got)-1] != b.RepoDir {
		t.Fatalf("docker build args = %v", got)
	}
}
