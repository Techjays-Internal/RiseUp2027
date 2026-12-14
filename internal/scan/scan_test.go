package scan

import (
	"encoding/json"
	"flag"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

var update = flag.Bool("update", false, "rewrite golden files")

func TestScanGolden(t *testing.T) {
	p, err := Scan("testdata/sample-app")
	if err != nil {
		t.Fatal(err)
	}
	got, _ := json.MarshalIndent(p, "", "  ")
	golden := filepath.Join("testdata", "sample-app.golden.json")
	if *update {
		if err := os.WriteFile(golden, append(got, '\n'), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	want, err := os.ReadFile(golden)
	if err != nil {
		t.Fatalf("missing golden file (run: go test ./internal/scan -update): %v", err)
	}
	if strings.TrimSpace(string(got)) != strings.TrimSpace(string(want)) {
		t.Errorf("profile differs from golden file.\n got: %s", got)
	}
}

func TestScanNeverReadsSecretEnvFile(t *testing.T) {
	p, err := Scan("testdata/sample-app")
	if err != nil {
		t.Fatal(err)
	}
	b, _ := json.Marshal(p)
	for _, leak := range []string{"CANARY_SECRET_NAME", "CANARY_SECRET_VALUE_MUST_NOT_LEAK"} {
		if strings.Contains(string(b), leak) {
			t.Fatalf("profile contains %q from .env: secret file must never be read", leak)
		}
	}
}

func TestScanDetects(t *testing.T) {
	p, err := Scan("testdata/sample-app")
	if err != nil {
		t.Fatal(err)
	}
	stores := map[string]string{}
	for _, d := range p.Datastores {
		stores[d.Engine] = d.Version
	}
	if stores["postgres"] != "19" {
		t.Errorf("postgres version = %q, want 19", stores["postgres"])
	}
	if _, ok := stores["redis"]; !ok {
		t.Error("redis not detected")
	}
	svc := map[string]Service{}
	for _, s := range p.Services {
		if _, dup := svc[s.Name]; dup {
			t.Errorf("duplicate service %q: Dockerfile must merge into its compose service", s.Name)
		}
		svc[s.Name] = s
	}
	if ev := datastoreEvidence(p, "postgres"); !strings.HasPrefix(ev, "compose.yaml") {
		t.Errorf("postgres evidence = %q, want the compose image", ev)
	}
	if api := svc["api"]; api.Kind != "app" || !equalInts(api.Ports, []int{8080, 9090}) || api.Dockerfile != "api/Dockerfile" {
		t.Errorf("api service = %+v", api)
	}
	if svc["web"].Kind != "proxy" || svc["db"].Kind != "datastore" {
		t.Errorf("classification wrong: web=%s db=%s", svc["web"].Kind, svc["db"].Kind)
	}
	if w := svc["worker"]; w.Origin != "kubernetes" || w.Replicas != 2 || !equalInts(w.Ports, []int{7000}) || w.HealthPath != "/healthz" {
		t.Errorf("worker = %+v", w)
	}
	if b := svc["billing"]; b.Origin != "kubernetes" || b.Dockerfile != "services/billing/src/Dockerfile" || !equalInts(b.Ports, []int{6000}) {
		t.Errorf("billing: Dockerfile in generic src/ dir must merge into the k8s service, got %+v", b)
	}
	if st := svc["static-site"]; st.BuildCtx != "." || len(st.MissingBuildInputs) != 1 || st.MissingBuildInputs[0] != "dist/" {
		t.Errorf("static-site: want repo-root context and missing dist/, got ctx=%q missing=%v", st.BuildCtx, st.MissingBuildInputs)
	}
	if st := svc["static-site"]; st.Dockerfile != "ops/Dockerfile.static-site" {
		t.Errorf("Dockerfile.<name> must name the service, got %+v", st)
	}
	if len(p.Warnings) != 0 {
		t.Errorf("unexpected warnings (templated YAML must be skipped): %v", p.Warnings)
	}
	if len(p.Sources.Helm) != 1 || p.Sources.Helm[0] != "charts/app" {
		t.Errorf("helm chart not recorded: %v", p.Sources.Helm)
	}
	for _, n := range []string{"API_TOKEN", "LOG_LEVEL", "DATABASE_URL", "QUEUE_NAME", "POSTGRES_PASSWORD"} {
		if !contains(p.EnvVarNames, n) {
			t.Errorf("env var name %s missing", n)
		}
	}
}

func TestScanEnvValues(t *testing.T) {
	p, err := Scan("testdata/sample-app")
	if err != nil {
		t.Fatal(err)
	}
	env := map[string]map[string]string{}
	for _, s := range p.Services {
		m := map[string]string{}
		for _, e := range s.Env {
			m[e.Name] = e.Value
		}
		env[s.Name] = m
	}
	api := env["api"]
	if api["APP_PORT"] != "8080" || api["REDIS_URL"] != "redis://cache:6379" || api["DATABASE_URL"] != "postgres://app@db/app" {
		t.Errorf("plain values must be kept: %v", api)
	}
	for _, dropped := range []string{"PUBLIC_HOST", "DB_PASSWORD", "ADMIN_URL"} {
		if _, ok := api[dropped]; ok {
			t.Errorf("%s must be dropped (interpolated, secret name or credentialed URL)", dropped)
		}
	}
	if env["db"]["POSTGRES_DB"] != "app" {
		t.Errorf("compose list form value missing: %v", env["db"])
	}
	if _, ok := env["db"]["POSTGRES_PASSWORD"]; ok {
		t.Error("secret-named list entry must be dropped")
	}
	w := env["worker"]
	if w["QUEUE_NAME"] != "jobs" || len(w) != 1 {
		t.Errorf("k8s: keep literal value only, drop valueFrom and $(...): %v", w)
	}
	b, _ := json.Marshal(p)
	for _, leak := range []string{"fixture-not-a-secret", "fixturepw"} {
		if strings.Contains(string(b), leak) {
			t.Errorf("profile leaks %q", leak)
		}
	}
}

func TestKeepEnvTruncates(t *testing.T) {
	out := keepEnv([]EnvValue{{Name: "LONG", Value: strings.Repeat("a", 500)}})
	if len(out) != 1 || len(out[0].Value) != maxEnvValueLen {
		t.Fatalf("value not truncated to %d: %d", maxEnvValueLen, len(out[0].Value))
	}
}

func TestKeepEnvDropsSecretLookingNames(t *testing.T) {
	in := []EnvValue{{Name: "STRIPE_KEY", Value: "v1"}, {Name: "AWS_SECRET_ACCESS_KEY", Value: "v2"}, {Name: "SESSION_SECRET", Value: "v3"},
		{Name: "DJANGO_SALT", Value: "v4"}, {Name: "SENTRY_DSN", Value: "v5"}, {Name: "DB_PASS", Value: "v6"}, {Name: "BASIC_AUTH", Value: "v7"},
		{Name: "MYSQL_PWD", Value: "v8"}, {Name: "LOG_LEVEL", Value: "info"}, {Name: "KEYCLOAK_REALM", Value: "demo"}}
	out := keepEnv(in)
	if len(out) != 2 || out[0].Name != "KEYCLOAK_REALM" || out[1].Name != "LOG_LEVEL" {
		t.Fatalf("only non-secret values may be kept: %+v", out)
	}
}

func TestContainerPort(t *testing.T) {
	cases := map[string]int{"8080": 8080, "80:8080": 8080, "127.0.0.1:80:8080/tcp": 8080,
		"${PORT:-80}:3000": 3000, "9000-9002": 9000, "bad": 0}
	for in, want := range cases {
		if got := containerPort(in); got != want {
			t.Errorf("containerPort(%q) = %d, want %d", in, got, want)
		}
	}
}

func TestClassifyImage(t *testing.T) {
	cases := []struct{ image, kind, engine, version string }{
		{"postgres:19-alpine", "datastore", "postgres", "19"},
		{"pgvector/pgvector:pg16", "datastore", "postgres", "16"},
		{"docker.io/library/mysql:8.4", "datastore", "mysql", "8.4"},
		{"valkey/valkey:8", "datastore", "redis", "8"},
		{"nginx:alpine", "proxy", "", ""},
		{"registry:5000/team/api:1.0", "app", "", ""},
	}
	for _, c := range cases {
		kind, ds := classifyImage(c.image)
		eng, ver := "", ""
		if ds != nil {
			eng, ver = ds.Engine, ds.Version
		}
		if kind != c.kind || eng != c.engine || ver != c.version {
			t.Errorf("classifyImage(%q) = %s/%s/%s, want %s/%s/%s", c.image, kind, eng, ver, c.kind, c.engine, c.version)
		}
	}
}

func datastoreEvidence(p *Profile, engine string) string {
	for _, d := range p.Datastores {
		if d.Engine == engine {
			return d.Evidence
		}
	}
	return ""
}

func equalInts(a, b []int) bool {
	if len(a) != len(b) {
		return false
	}
	for i := range a {
		if a[i] != b[i] {
			return false
		}
	}
	return true
}

func contains(l []string, s string) bool {
	for _, x := range l {
		if x == s {
			return true
		}
	}
	return false
}
