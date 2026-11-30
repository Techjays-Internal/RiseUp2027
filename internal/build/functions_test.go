package build

import (
	"archive/zip"
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/spec"
)

func fnSpec(pkg string) *spec.Spec {
	return &spec.Spec{App: "todo", Environment: "dev", Target: spec.Target{Cloud: "aws", Runtime: "function"},
		Services: []spec.Service{
			{Name: "create", Function: &spec.Function{Handler: "todos.create.create", Runtime: "python3.13", Trigger: "http", Package: pkg}},
			{Name: "web", Runtime: "serverless-container", Image: "nginx:1.29"},
		}}
}

func writeRepo(t *testing.T) string {
	repo := t.TempDir()
	must := func(p, c string) {
		os.MkdirAll(filepath.Dir(filepath.Join(repo, p)), 0o755)
		if err := os.WriteFile(filepath.Join(repo, p), []byte(c), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	must("fn/todos/create.py", "def create(e, c): return {}\n")
	must("fn/requirements.txt", "requests==2.32.3\n")
	must("fn/.env", "CANARY_SECRET_VALUE=do-not-ship\n")
	must("fn/__pycache__/x.pyc", "junk")
	return repo
}

func TestPackageDeterministicAndSafe(t *testing.T) {
	repo := writeRepo(t)
	var calls []execx.Cmd
	b := &Builder{Cfg: &config.Config{}, RepoDir: repo, DeployDir: t.TempDir(),
		Run: func(ctx context.Context, c execx.Cmd) (execx.Result, error) {
			calls = append(calls, c)
			return execx.Result{}, nil
		}}
	p1, err := b.Package(context.Background(), fnSpec("fn"))
	if err != nil {
		t.Fatal(err)
	}
	if len(p1) != 1 || p1[0].Service != "create" {
		t.Fatalf("want one package for the function service only, got %+v", p1)
	}
	if len(calls) != 1 || calls[0].Name != "python3" || !strings.Contains(strings.Join(calls[0].Args, " "), "-r") {
		t.Errorf("requirements.txt must be installed with pip, calls=%v", calls)
	}
	zr, err := zip.OpenReader(p1[0].Path)
	if err != nil {
		t.Fatal(err)
	}
	var names []string
	for _, f := range zr.File {
		names = append(names, f.Name)
		if !f.Modified.Equal(zipEpoch) {
			t.Errorf("%s has a non-fixed timestamp", f.Name)
		}
	}
	zr.Close()
	joined := strings.Join(names, ",")
	if strings.Contains(joined, ".env") || strings.Contains(joined, "__pycache__") {
		t.Errorf("secret or cache file shipped: %v", names)
	}
	if !strings.Contains(joined, "todos/create.py") {
		t.Errorf("handler missing: %v", names)
	}
	p2, err := b.Package(context.Background(), fnSpec("fn"))
	if err != nil {
		t.Fatal(err)
	}
	if p1[0].SHA256 != p2[0].SHA256 {
		t.Error("packages must be reproducible byte for byte")
	}
}

func TestPackageRejectsEscape(t *testing.T) {
	repo := writeRepo(t)
	b := &Builder{Cfg: &config.Config{}, RepoDir: repo, DeployDir: t.TempDir(),
		Run: func(ctx context.Context, c execx.Cmd) (execx.Result, error) { return execx.Result{}, nil }}
	if _, err := b.Package(context.Background(), fnSpec("../outside")); err == nil {
		t.Fatal("a package path outside the repository must be rejected")
	}
}

func TestGCPEmulatorImagesStayLocal(t *testing.T) {
	c := &config.Config{Targets: config.Targets{GCP: config.GCPTarget{Emulator: true, Region: "us-central1", Project: "p"}}}
	b := &Builder{Cfg: c, Cloud: "gcp"}
	if !b.localOnly() || b.Registry() != "infra-pilot" {
		t.Errorf("gcp emulator: want local images, got registry %q", b.Registry())
	}
	c.Targets.GCP.Emulator = false
	if got := b.Registry(); got != "us-central1-docker.pkg.dev/p" {
		t.Errorf("gcp real: registry = %q", got)
	}
	if (&Builder{Cfg: c}).localOnly() {
		t.Error("aws must push")
	}
}

func TestWriteVarsIncludesFunctionPackages(t *testing.T) {
	p := filepath.Join(t.TempDir(), "vars.json")
	if err := WriteVars(p, []Image{{Service: "web", Ref: "r:1"}}, []FunctionPackage{{Service: "create", Path: "/abs/function.zip"}}); err != nil {
		t.Fatal(err)
	}
	b, _ := os.ReadFile(p)
	if !strings.Contains(string(b), `"function_packages"`) || !strings.Contains(string(b), "/abs/function.zip") || !strings.Contains(string(b), `"web": "r:1"`) {
		t.Errorf("var file wrong: %s", b)
	}
}
