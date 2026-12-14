package build

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"reflect"
	"regexp"
	"strings"
	"testing"

	"infra-pilot/internal/execx"
	"infra-pilot/internal/spec"
)

func composeSpec() *spec.Spec {
	return &spec.Spec{App: "shop", Environment: "dev",
		Target:  spec.Target{Cloud: "aws", Runtime: ComposeHostRuntime},
		Secrets: []spec.Secret{{Name: "db-password", Length: 40}, {Name: "api-token", Length: 16}},
		Services: []spec.Service{{Name: "web",
			Env: []spec.EnvVar{{Name: "LOG_LEVEL", Value: "info"}, {Name: "APP_MODE", Value: "prod"},
				{Name: "QUEUE_URL", Value: "resource:jobs.url"}, {Name: "EMPTY", Value: ""}},
			SecretEnv: []spec.EnvVar{{Name: "DB_PASSWORD", Value: "secret:db-password"},
				{Name: "REDIS_PASSWORD", Value: "datastore:cache.password"}, {Name: "DATABASE_URL", Value: "datastore:db.url"}},
		}}}
}

func TestStackParams(t *testing.T) {
	params, skipped := StackParams(composeSpec())
	got := map[string]Param{}
	for _, p := range params {
		got[p.Key] = p
	}
	if p := got["DB_PASSWORD"]; !p.Secure || p.Length != 40 {
		t.Errorf("DB_PASSWORD: %+v", p)
	}
	if p := got["API_TOKEN"]; !p.Secure || p.Length != minSecretLength {
		t.Errorf("spec secret api-token must be API_TOKEN with at least %d chars: %+v", minSecretLength, p)
	}
	// Service-level settings never reach the stack .env (the compose client reads it too).
	for _, k := range []string{"LOG_LEVEL", "APP_MODE", "QUEUE_URL", "EMPTY", "REDIS_PASSWORD", "DATABASE_URL"} {
		if _, ok := got[k]; ok {
			t.Errorf("%s is a service setting and must not be a stack parameter", k)
		}
	}
	if len(params) != 2 || len(skipped) != 4 {
		t.Errorf("params = %v, skipped = %v", params, skipped)
	}
}

func TestStackParamsNeverWritesComposeClientSettings(t *testing.T) {
	s := composeSpec()
	s.Services[0].Env = append(s.Services[0].Env, spec.EnvVar{Name: "DOCKER_HOST", Value: "tcp://log-socket:2375"})
	params, _ := StackParams(s)
	for _, p := range params {
		if p.Key == "DOCKER_HOST" {
			t.Fatal("DOCKER_HOST from a service must never reach the stack .env: it redirects docker compose itself")
		}
	}
}

func TestRandomSecret(t *testing.T) {
	a, _ := randomSecret(32)
	b, _ := randomSecret(32)
	if len(a) != 32 || a == b || !regexp.MustCompile(`^[A-Za-z0-9_-]+$`).MatchString(a) {
		t.Errorf("want 32 distinct URL-safe characters, got %q %q", a, b)
	}
}

func TestEnsureParametersOnlyMissingAndNoLeak(t *testing.T) {
	var log bytes.Buffer
	var puts []map[string]string
	var files []string
	f := &fakeAWS{}
	f.out = func(c execx.Cmd) string {
		if c.Args[1] == "get-parameters-by-path" {
			return `["/shop/LOG_LEVEL", "/shop/API_TOKEN"]`
		}
		return ""
	}
	f.fail = func(c execx.Cmd) error {
		if c.Args[1] != "put-parameter" {
			return nil
		}
		arg := c.Args[3]
		if c.Args[2] != "--cli-input-json" || !strings.HasPrefix(arg, "file://") {
			t.Fatalf("value must be passed in a file: %v", c.Args)
		}
		path := strings.TrimPrefix(arg, "file://")
		st, err := os.Stat(path)
		if err != nil || st.Mode().Perm() != 0o600 {
			t.Fatalf("parameter file must be 0600: %v %v", st, err)
		}
		raw, _ := os.ReadFile(path)
		var in map[string]string
		_ = json.Unmarshal(raw, &in)
		puts = append(puts, in)
		files = append(files, path)
		if in["Name"] == "/shop/REDIS_PASSWORD" {
			return errors.New("aws ssm failed (exit 254): An error occurred (ParameterAlreadyExists)")
		}
		return nil
	}
	b := &Builder{Cfg: awsCfg(), Run: f.run, Log: &log}
	rep, err := b.EnsureParameters(context.Background(), composeSpec(), "shop")
	if err != nil {
		t.Fatal(err)
	}
	if want := []string{"DB_PASSWORD"}; !reflect.DeepEqual(rep.Created, want) {
		t.Errorf("created = %v, want %v", rep.Created, want)
	}
	if want := []string{"API_TOKEN"}; !reflect.DeepEqual(rep.Existing, want) {
		t.Errorf("existing = %v, want %v", rep.Existing, want)
	}
	var secrets []string
	for _, in := range puts {
		if in["Name"] == "/shop/LOG_LEVEL" || in["Name"] == "/shop/API_TOKEN" {
			t.Errorf("existing parameter %s must not be written", in["Name"])
		}
		switch in["Name"] {
		case "/shop/DB_PASSWORD", "/shop/REDIS_PASSWORD":
			if in["Type"] != "SecureString" || len(in["Value"]) < 32 {
				t.Errorf("%s: want a generated SecureString, got type %s len %d", in["Name"], in["Type"], len(in["Value"]))
			}
			secrets = append(secrets, in["Value"])
		case "/shop/APP_MODE":
			if in["Type"] != "String" || in["Value"] != "prod" {
				t.Errorf("APP_MODE: %+v", in)
			}
		}
	}
	if len(secrets) != 1 {
		t.Fatalf("want 1 generated secret, got %d", len(secrets))
	}
	for _, sec := range secrets {
		for _, c := range f.calls {
			if strings.Contains(strings.Join(append(append([]string{}, c.Args...), c.Env...), " "), sec) {
				t.Errorf("secret value leaked into command %v", c.Args)
			}
		}
		if strings.Contains(log.String(), sec) {
			t.Error("secret value leaked into the log")
		}
		for _, sk := range rep.Skipped {
			if strings.Contains(sk, sec) {
				t.Error("secret value leaked into the report")
			}
		}
	}
	for _, p := range files {
		if _, err := os.Stat(p); err == nil {
			t.Errorf("parameter file %s must be removed", p)
		}
	}
}

func TestEnsureParametersListFailure(t *testing.T) {
	f := &fakeAWS{fail: func(c execx.Cmd) error { return errors.New("AccessDenied") }}
	b := &Builder{Cfg: awsCfg(), Run: f.run}
	if _, err := b.EnsureParameters(context.Background(), composeSpec(), "shop"); err == nil {
		t.Fatal("a failed listing must fail (never overwrite blindly)")
	}
	if f.has("put-parameter") {
		t.Error("no put after a failed listing")
	}
}

func TestRemoveTempWarnsOnFailure(t *testing.T) {
	var log strings.Builder
	b := &Builder{Log: &log}
	b.removeTemp(filepath.Join(t.TempDir(), "gone.json")) // already gone: nothing to say
	if log.Len() != 0 {
		t.Fatalf("unexpected warning: %q", log.String())
	}
	dir := t.TempDir()
	if err := os.WriteFile(filepath.Join(dir, "x"), []byte("x"), 0o600); err != nil {
		t.Fatal(err)
	}
	b.removeTemp(dir) // a non-empty directory cannot be removed
	if !strings.Contains(log.String(), "warning: could not remove temporary parameter file") {
		t.Fatalf("no warning: %q", log.String())
	}
}
