package target

import (
	"context"
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strings"
	"testing"
	"time"

	"infra-pilot/internal/config"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/prompts"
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
	if !strings.Contains(out, `backend "s3" {}`) || !strings.Contains(out, "region = var.region") ||
		!strings.Contains(out, `variable "region"`) || strings.Contains(out, "us-east-1") {
		t.Errorf("aws providers.tf wrong (region must come from var.region, never a literal):\n%s", out)
	}
	if b := tg.BackendHCL(sp("aws", "vm")); !strings.Contains(b, `key          = "shop/dev/terraform.tfstate"`) || !strings.Contains(b, "use_lockfile = true") || strings.Contains(b, "us-east-1") {
		t.Errorf("aws backend wrong (no region in backend.hcl):\n%s", b)
	}
}

func TestExecEnvBothClouds(t *testing.T) {
	env := strings.Join(ExecEnv(cfg()), " ")
	for _, want := range []string{"AWS_ENDPOINT_URL=http://localhost:4566", "TF_VAR_region=us-east-1", "GOOGLE_OAUTH_ACCESS_TOKEN=fake", "GOOGLE_PROJECT=p1"} {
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
		// pgvector runs on RDS PostgreSQL 15+ and Cloud SQL: it no longer forces a container.
		{"pgvector image", profileWith(nil, []scan.Service{{Kind: "datastore", Image: "pgvector/pgvector:pg16"}}), false},
		{"timescale image", profileWith(nil, []scan.Service{{Kind: "datastore", Image: "timescale/timescaledb:latest-pg16"}}), true},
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

func TestAWSBackendCommitsNoBucketAndPassesItAtInit(t *testing.T) {
	c := &config.Config{Targets: config.Targets{AWS: config.AWSTarget{Region: "us-east-1", AccountID: "123456789012"}}}
	t.Setenv(config.StateBucketEnv, "")
	tg, _ := For(c, "aws")
	s := &spec.Spec{App: "shop-staging", Environment: "staging", Target: spec.Target{Cloud: "aws"}}
	hcl := tg.BackendHCL(s)
	if strings.Contains("\n"+hcl, "\nbucket") || strings.Contains(hcl, "123456789012") {
		t.Errorf("backend.hcl must not name the bucket or the account:\n%s", hcl)
	}
	if !strings.Contains(hcl, `key          = "shop-staging/staging/terraform.tfstate"`) {
		t.Errorf("staging needs its own state key:\n%s", hcl)
	}
	args, err := BackendArgs(tg)
	if err != nil || len(args) != 2 || args[0] != "bucket=infra-pilot-state-123456789012-use1" || args[1] != "region=us-east-1" {
		t.Errorf("BackendArgs = %v, %v", args, err)
	}
	c.Targets.AWS.AccountID = ""
	if _, err := BackendArgs(tg); err == nil {
		t.Error("an unknown account with no configured bucket must fail clearly, not init without a bucket")
	}
	gcp, _ := For(c, "gcp")
	if a, err := BackendArgs(gcp); a != nil || err != nil {
		t.Errorf("GCP keeps its bucket in the backend file: %v %v", a, err)
	}
}

func TestDescribeModulesIncludesEnvironmentVariables(t *testing.T) {
	root := t.TempDir()
	dir := filepath.Join(root, "modules", "aws", "net")
	_ = os.MkdirAll(dir, 0o755)
	_ = os.WriteFile(filepath.Join(dir, "variables.tf"), []byte(`variable "name" {}`), 0o644)
	_ = os.WriteFile(filepath.Join(dir, "variables_env.tf"), []byte(`variable "nat_gateway_per_az" {}`), 0o644)
	d, err := DescribeModules(root, "aws")
	if err != nil || !strings.Contains(d, "nat_gateway_per_az") {
		t.Errorf("the AI must see variables_*.tf inputs: %v\n%s", err, d)
	}
}

func TestStateBucketHardening(t *testing.T) {
	var pol struct {
		Statement []struct {
			Effect, Principal, Action string
			Resource                  []string
			Condition                 map[string]map[string]string
		}
	}
	if err := json.Unmarshal([]byte(StateBucketPolicy("infra-pilot-state-x")), &pol); err != nil {
		t.Fatalf("bucket policy is not valid JSON: %v", err)
	}
	s := pol.Statement[0]
	if len(pol.Statement) != 1 || s.Effect != "Deny" || s.Principal != "*" || s.Action != "s3:*" ||
		s.Condition["Bool"]["aws:SecureTransport"] != "false" {
		t.Errorf("policy must deny every non-TLS request: %+v", pol)
	}
	if !slices.Equal(s.Resource, []string{"arn:aws:s3:::infra-pilot-state-x", "arn:aws:s3:::infra-pilot-state-x/*"}) {
		t.Errorf("policy must cover the bucket and its objects: %v", s.Resource)
	}
	var enc struct {
		Rules []struct {
			ApplyServerSideEncryptionByDefault struct{ SSEAlgorithm, KMSMasterKeyID string }
			BucketKeyEnabled                   bool
		}
	}
	if err := json.Unmarshal([]byte(StateBucketEncryption), &enc); err != nil {
		t.Fatal(err)
	}
	if r := enc.Rules[0]; r.ApplyServerSideEncryptionByDefault.SSEAlgorithm != "aws:kms" || r.ApplyServerSideEncryptionByDefault.KMSMasterKeyID != "" || !r.BucketKeyEnabled {
		t.Errorf("state bucket must use SSE-KMS with the AWS managed key and a bucket key: %+v", enc)
	}
	steps := stateBucketHardening("b")
	if len(steps) != 2 || steps[0].apply[1] != "put-bucket-encryption" || steps[1].apply[1] != "put-bucket-policy" {
		t.Fatalf("unexpected hardening steps: %+v", steps)
	}
	for _, st := range steps {
		if !strings.HasPrefix(st.check[1], "get-") {
			t.Errorf("idempotency checks must be read-only calls: %v", st.check)
		}
	}
}

// The selection prompt must describe every supported runtime (no option is silently unreachable),
// keep a deterministic tie-break that follows its rule order (eval metric target_consistency), and
// no longer carry the fixed Fargate-first order or the "one runtime for the whole app" rule.
func TestTargetPromptCoversEverySupportedRuntime(t *testing.T) {
	for _, opt := range Supported {
		_, rt, _ := strings.Cut(opt, ":")
		if !strings.Contains(prompts.Target, "`"+rt+"`") {
			t.Errorf("target prompt does not describe runtime %s", rt)
		}
	}
	for _, want := range []string{"Where the app runs today is the strongest signal", "Tie-break (stable choice)", "decide by the rule order itself", "pgvector alone does NOT need a container"} {
		if !strings.Contains(prompts.Target, want) {
			t.Errorf("target prompt misses %q", want)
		}
	}
	for _, gone := range []string{"one runtime for the whole app", "fixed order: aws:serverless-container"} {
		if strings.Contains(prompts.Target, gone) {
			t.Errorf("target prompt still says %q", gone)
		}
	}
	// Every current-platform kind the scanner emits is mapped in the prompt.
	for _, k := range []string{scan.PlatformComposeServer, scan.PlatformVercel, scan.PlatformNetlify, scan.PlatformFly, scan.PlatformHeroku,
		scan.PlatformAppEngine, scan.PlatformStatic, scan.PlatformServerless, scan.PlatformSAM, scan.PlatformKubernetes, scan.PlatformContainer} {
		if !strings.Contains(prompts.Target, "`"+k+"`") {
			t.Errorf("target prompt does not map current platform %s", k)
		}
	}
	if !slices.Contains(Supported, "aws:static") {
		t.Error("aws:static must be supported")
	}
}
