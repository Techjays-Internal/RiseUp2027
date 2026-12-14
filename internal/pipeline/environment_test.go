package pipeline

import (
	"context"
	"io"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"infra-pilot/internal/config"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/target"
)

func devSpec() *spec.Spec {
	return &spec.Spec{APIVersion: spec.APIVersion, App: "shop", Environment: "dev",
		Target: spec.Target{Cloud: "aws", Runtime: "serverless-container", Region: "us-east-1"},
		Services: []spec.Service{
			{Name: "web", Image: "nginx:1.27", Port: 80, Public: true, HealthPath: "/", CPU: 256, Memory: 512, Replicas: 1,
				Env: []spec.EnvVar{{Name: "API_URL", Value: "http://api.shop.local:8080"}}},
			{Name: "api", Image: "ghcr.io/x/api:1", Port: 8080, CPU: 256, Memory: 512, Replicas: 1},
		}}
}

func TestStagingDeploymentLivesNextToDev(t *testing.T) {
	root := t.TempDir()
	c := &config.Config{Root: root}
	dev := New(c, config.DeploymentName("shop", "dev"), io.Discard)
	stg := New(c, config.DeploymentName("shop", "staging"), io.Discard)
	if dev.DeployDir() != filepath.Join(root, "deployments", "shop") {
		t.Errorf("dev deployment folder changed: %s", dev.DeployDir())
	}
	if stg.DeployDir() != filepath.Join(root, "deployments", "shop-staging") || stg.RunsDir() == dev.RunsDir() {
		t.Errorf("staging must have its own deployment and run folders: %s %s", stg.DeployDir(), stg.RunsDir())
	}
	// State keys: dev keeps shop/dev (existing state is found); staging gets its own key.
	tg, _ := target.For(&config.Config{Targets: config.Targets{AWS: config.AWSTarget{Region: "us-east-1"}}}, "aws")
	if k := tg.BackendHCL(&spec.Spec{App: "shop", Environment: "dev"}); !strings.Contains(k, `"shop/dev/terraform.tfstate"`) {
		t.Errorf("dev state key changed:\n%s", k)
	}
	if k := tg.BackendHCL(&spec.Spec{App: "shop-staging", Environment: "staging"}); !strings.Contains(k, `"shop-staging/staging/terraform.tfstate"`) {
		t.Errorf("staging state key:\n%s", k)
	}
}

func TestDeriveStagingSpecFromReviewedDevSpec(t *testing.T) {
	root := t.TempDir()
	c := &config.Config{Root: root, Targets: config.Targets{AWS: config.AWSTarget{Region: "us-east-1"}}}
	base := filepath.Join(root, "deployments", "shop")
	if err := os.MkdirAll(filepath.Join(base, "build", "web"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := devSpec().Save(filepath.Join(base, "deploy.yaml")); err != nil {
		t.Fatal(err)
	}
	_ = os.WriteFile(filepath.Join(base, "build", "web", "Dockerfile"), []byte("FROM nginx\n"), 0o644)
	_ = os.WriteFile(filepath.Join(base, "app-profile.json"), []byte("{}"), 0o644)

	p := New(c, "shop-staging", io.Discard)
	if p.BaseSpecPath("staging") == "" || New(c, "shop", io.Discard).BaseSpecPath("dev") != "" {
		t.Fatal("BaseSpecPath: staging derives from dev; dev derives from nothing")
	}
	s, err := p.Spec(context.Background(), "", "staging", spec.Target{}, false)
	if err != nil {
		t.Fatal(err)
	}
	if s.App != "shop-staging" || s.Environment != "staging" {
		t.Errorf("derived identity: %s/%s", s.App, s.Environment)
	}
	if v := s.Services[0].Env[0].Value; v != "http://api.shop-staging.local:8080" {
		t.Errorf("service discovery must follow the staging namespace, got %s", v)
	}
	for _, sv := range s.Services {
		if sv.Replicas < 2 || sv.CPU < 512 || sv.Memory < 1024 {
			t.Errorf("staging floor not applied to %s: %+v", sv.Name, sv)
		}
	}
	if len(s.Resources) != 1 || s.Resources[0].Origin != "service:web" {
		t.Errorf("public service needs its CloudFront front door on real AWS: %+v", s.Resources)
	}
	for _, f := range []string{"deploy.yaml", "app-profile.json", filepath.Join("build", "web", "Dockerfile")} {
		if !fileExists(filepath.Join(p.DeployDir(), f)) {
			t.Errorf("%s not in the staging deployment", f)
		}
	}
	// The dev spec is untouched.
	d, _ := spec.Load(filepath.Join(base, "deploy.yaml"))
	if d.App != "shop" || d.Environment != "dev" || d.Services[0].Replicas != 1 {
		t.Errorf("dev spec modified: %+v", d)
	}
}

func TestInitArgsPassBucketAtRunTime(t *testing.T) {
	root := t.TempDir()
	t.Setenv(config.StateBucketEnv, "")
	c := &config.Config{Root: root, Targets: config.Targets{AWS: config.AWSTarget{Region: "us-east-1", AccountID: "123456789012"}}}
	p := New(c, "shop-staging", io.Discard)
	args, err := p.initArgs(&spec.Spec{App: "shop-staging", Environment: "staging", Target: spec.Target{Cloud: "aws"}})
	if err != nil {
		t.Fatal(err)
	}
	if len(args) != 3 || args[0] != p.backendFile() || args[1] != "bucket=infra-pilot-state-123456789012-use1" || args[2] != "region=us-east-1" {
		t.Errorf("init args = %v", args)
	}
}
