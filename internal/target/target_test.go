package target

import (
	"context"
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"infra-pilot/internal/config"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/scan"
	"infra-pilot/internal/spec"
)

func cfg() *config.Config {
	return &config.Config{Targets: config.Targets{
		AWS: config.AWSTarget{Emulator: true, Endpoint: "http://localhost:4566", Region: "us-east-1", StateBucket: "st"},
		GCP: config.GCPTarget{Emulator: true, Endpoint: "http://localhost:4588", Project: "p1", Region: "us-central1",
			StateBucket: "st-gcp", ContainerEndpoint: "http://container.localhost:4588/v1/"},
	}}
}

func sp(cloud, runtime string) *spec.Spec {
	return &spec.Spec{App: "shop", Environment: "dev", Target: spec.Target{Cloud: cloud, Runtime: runtime},
		Services: []spec.Service{{Name: "web"}}}
}

func TestValidate(t *testing.T) {
	for _, ok := range Supported {
		c, r, _ := strings.Cut(ok, ":")
		if err := Validate(c, r); err != nil {
			t.Errorf("%s rejected: %v", ok, err)
		}
	}
	for _, bad := range [][2]string{{"azure", "vm"}, {"aws", "mainframe"}} {
		if Validate(bad[0], bad[1]) == nil {
			t.Errorf("%v accepted", bad)
		}
	}
}

func TestGCPProvidersEmulator(t *testing.T) {
	tg, _ := For(cfg(), "gcp")
	out := tg.ProvidersTF(sp("gcp", "serverless-container"))
	for _, want := range []string{`backend "gcs" {}`, `project = "p1"`, `cloud_run_v2_custom_endpoint`, `"http://localhost:4588/v2/"`,
		`container_custom_endpoint`, `"http://container.localhost:4588/v1/"`, `compute_custom_endpoint`, `managed-by  = "infra-pilot"`} {
		if !strings.Contains(out, want) {
			t.Errorf("providers.tf missing %q", want)
		}
	}
	if strings.Contains(out, `provider "kubernetes"`) || strings.Contains(out, `provider "kubectl"`) {
		t.Error("kubernetes provider must only appear for kubernetes runtimes")
	}
	b := tg.BackendHCL(sp("gcp", "serverless-container"))
	if !strings.Contains(b, `bucket = "st-gcp"`) || !strings.Contains(b, `prefix = "shop/dev"`) || !strings.Contains(b, "storage_custom_endpoint") {
		t.Errorf("backend.hcl wrong:\n%s", b)
	}
}

func TestGCPRealProjectHasNoEmulatorEndpoints(t *testing.T) {
	c := cfg()
	c.Targets.GCP.Emulator = false
	tg, _ := For(c, "gcp")
	if out := tg.ProvidersTF(sp("gcp", "vm")); strings.Contains(out, "custom_endpoint") {
		t.Error("real projects must not use emulator endpoints")
	}
	if b := tg.BackendHCL(sp("gcp", "vm")); strings.Contains(b, "access_token") {
		t.Error("real projects must not use a fake token")
	}
}

func TestKubernetesProvider(t *testing.T) {
	for _, cloud := range []string{"aws", "gcp"} {
		tg, _ := For(cfg(), cloud)
		s := sp(cloud, "serverless-container")
		s.Services = append(s.Services, spec.Service{Name: "api", Runtime: "kubernetes"})
		out := tg.ProvidersTF(s)
		// Both clouds use alekc/kubectl; AWS issues the token for the EKS admin role.
		want := []string{`provider "kubectl"`, "local.kubernetes.host", `alekc/kubectl`}
		if cloud == "aws" {
			want[1] = "data.aws_eks_cluster_auth.k8s.token"
		}
		if !strings.Contains(out, want[0]) || !strings.Contains(out, want[1]) || !strings.Contains(out, want[2]) {
			t.Errorf("%s: kubernetes provider missing for a kubernetes service", cloud)
		}
	}
}

func TestAWSProvidersUnchanged(t *testing.T) {
	tg, _ := For(cfg(), "aws")
	out := tg.ProvidersTF(sp("aws", "serverless-container"))
	if !strings.Contains(out, `backend "s3" {}`) || !strings.Contains(out, `region = "us-east-1"`) {
		t.Errorf("aws providers.tf wrong:\n%s", out)
	}
	if b := tg.BackendHCL(sp("aws", "vm")); !strings.Contains(b, `key          = "shop/dev/terraform.tfstate"`) || !strings.Contains(b, "use_lockfile = true") {
		t.Errorf("aws backend wrong:\n%s", b)
	}
}

func TestExecEnvBothClouds(t *testing.T) {
	env := strings.Join(ExecEnv(cfg()), " ")
	for _, want := range []string{"AWS_ENDPOINT_URL=http://localhost:4566", "GOOGLE_OAUTH_ACCESS_TOKEN=fake", "GOOGLE_PROJECT=p1"} {
		if !strings.Contains(env, want) {
			t.Errorf("env missing %s", want)
		}
	}
}

type fakeLLM struct {
	reply string
	got   llm.Request
}

func (f *fakeLLM) Name() string { return "fake" }
func (f *fakeLLM) Complete(_ context.Context, r llm.Request) (*llm.Response, error) {
	f.got = r
	return &llm.Response{JSON: json.RawMessage(f.reply)}, nil
}

func profileWith(stores []scan.Datastore, svcs []scan.Service) *scan.Profile {
	return &scan.Profile{Repo: "app", Datastores: stores, Services: svcs}
}

func TestNeedsTCPDatastore(t *testing.T) {
	cases := []struct {
		name string
		p    *scan.Profile
		want bool
	}{
		{"redis", profileWith([]scan.Datastore{{Engine: "redis"}}, nil), true},
		{"pgvector image", profileWith(nil, []scan.Service{{Kind: "datastore", Image: "pgvector/pgvector:pg16"}}), true},
		{"plain postgres", profileWith([]scan.Datastore{{Engine: "postgres"}}, []scan.Service{{Kind: "datastore", Image: "postgres:18"}}), false},
		{"stateless", profileWith(nil, []scan.Service{{Kind: "app", Image: "web:1"}}), false},
	}
	for _, c := range cases {
		if got := NeedsTCPDatastore(c.p); got != c.want {
			t.Errorf("%s: got %v want %v", c.name, got, c.want)
		}
	}
}

func TestChooseAppliesFitRules(t *testing.T) {
	c := &config.Config{Root: t.TempDir()}
	f := &fakeLLM{reply: `{"cloud":"gcp","runtime":"serverless-container","reason":"cheapest","estimates":[{"option":"gcp:serverless-container","monthly_usd":12,"assumptions":"1 replica"}],"alternatives":[]}`}
	prof := profileWith([]scan.Datastore{{Engine: "redis"}}, nil)
	d, err := Choose(context.Background(), f, c, prof)
	if err != nil {
		t.Fatal(err)
	}
	if d.Cloud != "gcp" || d.Runtime != "kubernetes" || d.Adjusted == "" {
		t.Fatalf("Cloud Run cannot host Redis: want gcp:kubernetes with an explanation, got %+v", d)
	}
	if f.got.Effort != "medium" || !strings.Contains(f.got.Prompt, "Supported options") {
		t.Errorf("prompt or effort not as expected: effort=%q", f.got.Effort)
	}
}

func TestChooseKeepsFitChoiceAndSummarises(t *testing.T) {
	c := &config.Config{Root: t.TempDir()}
	f := &fakeLLM{reply: `{"cloud":"aws","runtime":"serverless-container","reason":"fits","estimates":[{"option":"aws:serverless-container","monthly_usd":30,"assumptions":"x"}],"alternatives":["gcp:kubernetes"]}`}
	d, err := Choose(context.Background(), f, c, profileWith(nil, nil))
	if err != nil {
		t.Fatal(err)
	}
	if d.Adjusted != "" || d.Summary() != "aws:serverless-container (aws:serverless-container ~$30/mo)" {
		t.Fatalf("unexpected decision %+v / %q", d, d.Summary())
	}
}

func TestChooseSkipsDisabledCloud(t *testing.T) {
	c := &config.Config{Root: t.TempDir()}
	c.Targets.GCP.Disabled = true
	f := &fakeLLM{reply: `{"cloud":"aws","runtime":"serverless-container","reason":"only AWS","estimates":[],"alternatives":[]}`}
	if _, err := Choose(context.Background(), f, c, profileWith(nil, nil)); err != nil {
		t.Fatal(err)
	}
	if strings.Contains(f.got.Prompt, "- gcp:") {
		t.Error("disabled cloud offered to the AI")
	}
	f.reply = `{"cloud":"gcp","runtime":"kubernetes","reason":"x","estimates":[],"alternatives":[]}`
	if _, err := Choose(context.Background(), f, c, profileWith(nil, nil)); err == nil {
		t.Error("a disabled cloud must be refused")
	}
}

// TestProvidersValidateWithTerraform runs `terraform init -backend=false && terraform validate`
// on the generated providers.tf for each cloud (with and without Kubernetes).
// Opt-in: INFRA_PILOT_TF_VALIDATE=1 (downloads providers).
func TestProvidersValidateWithTerraform(t *testing.T) {
	if os.Getenv("INFRA_PILOT_TF_VALIDATE") == "" {
		t.Skip("set INFRA_PILOT_TF_VALIDATE=1 to run")
	}
	for _, tc := range []struct{ cloud, runtime string }{{"aws", "serverless-container"}, {"gcp", "serverless-container"}, {"gcp", "kubernetes"}, {"aws", "kubernetes"}} {
		t.Run(tc.cloud+"-"+tc.runtime, func(t *testing.T) {
			dir := t.TempDir()
			tg, _ := For(cfg(), tc.cloud)
			s := sp(tc.cloud, tc.runtime)
			main := "variable \"images\" {\n  type    = map(string)\n  default = {}\n}\n"
			if tc.runtime == "kubernetes" {
				main += "locals {\n  kubernetes = { host = \"https://127.0.0.1:6443\", token = null, cluster_ca_certificate = null, cluster_name = \"c\" }\n}\n"
			}
			os.WriteFile(filepath.Join(dir, "providers.tf"), []byte(tg.ProvidersTF(s)), 0o644)
			os.WriteFile(filepath.Join(dir, "main.tf"), []byte(main), 0o644)
			ctx, cancel := context.WithTimeout(context.Background(), 5*time.Minute)
			defer cancel()
			for _, args := range [][]string{{"init", "-backend=false", "-input=false", "-no-color"}, {"validate", "-no-color"}} {
				cmd := exec.CommandContext(ctx, "terraform", args...)
				cmd.Dir = dir
				if out, err := cmd.CombinedOutput(); err != nil {
					t.Fatalf("terraform %s: %v\n%s", args[0], err, out)
				}
			}
		})
	}
}

func TestFileMountsFitRule(t *testing.T) {
	withFiles := profileWith(nil, []scan.Service{{Kind: "app", Name: "web", Files: []scan.FileMount{{Path: "/app/motd.txt", Source: "web/motd.txt"}}}})
	cases := []struct{ cloud, runtime, want string }{
		{"gcp", "serverless-container", "gcp:kubernetes"},
		{"gcp", "vm", "gcp:kubernetes"},
		{"gcp", "kubernetes", "gcp:kubernetes"},
		{"aws", "function", "aws:serverless-container"},
		{"aws", "serverless-container", "aws:serverless-container"},
		{"aws", "kubernetes", "aws:kubernetes"},
	}
	for _, c := range cases {
		d := &Decision{Cloud: c.cloud, Runtime: c.runtime}
		applyFitRules(d, withFiles)
		if got := d.Cloud + ":" + d.Runtime; got != c.want {
			t.Errorf("%s:%s: got %s want %s", c.cloud, c.runtime, got, c.want)
		}
		if (c.cloud+":"+c.runtime != c.want) != (d.Adjusted != "") {
			t.Errorf("%s:%s: adjusted note %q", c.cloud, c.runtime, d.Adjusted)
		}
	}
	d := &Decision{Cloud: "gcp", Runtime: "serverless-container"}
	applyFitRules(d, profileWith(nil, []scan.Service{{Kind: "app", Name: "web"}}))
	if d.Runtime != "serverless-container" {
		t.Fatalf("no files: Cloud Run is fine, got %s", d.Runtime)
	}
}
