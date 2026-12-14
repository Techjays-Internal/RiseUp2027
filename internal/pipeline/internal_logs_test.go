package pipeline

import (
	"os"
	"path/filepath"
	"testing"

	"infra-pilot/internal/config"
)

func TestInternalFailurePatterns(t *testing.T) {
	failing := []string{
		"Waiting for db: Name or service not known",
		"Waiting for redis",
		"connect ECONNREFUSED 10.0.1.5:5432",
		"could not translate host name \"db\" to address",
		"dial tcp: lookup db on 10.0.0.2:53: no such host",
		"Connection refused (localhost:6379)",
	}
	for _, l := range failing {
		if !internalFailureRx.MatchString(l) {
			t.Errorf("should count as a connection failure: %q", l)
		}
	}
	healthy := []string{"Connected to db", "Processing vote for 'a' by 'x'", "Found redis at 10.0.1.4", "GET / 200"}
	for _, l := range healthy {
		if internalFailureRx.MatchString(l) {
			t.Errorf("should not count as a failure: %q", l)
		}
	}
}

func TestUsesServiceConnect(t *testing.T) {
	root := t.TempDir()
	p := &P{Cfg: &config.Config{Root: root}, App: "shop"}
	if p.usesServiceConnect() {
		t.Fatal("no main.tf: Service Connect is not used")
	}
	os.MkdirAll(p.TFDir(), 0o755)
	os.WriteFile(filepath.Join(p.TFDir(), "main.tf"), []byte(`module "web" { service_connect_namespace = module.network.namespace_arn }`), 0o644)
	if !p.usesServiceConnect() {
		t.Fatal("main.tf enables Service Connect")
	}
}

func TestShortLine(t *testing.T) {
	if got := shortLine("abcdef", 4); got != "abc…" {
		t.Fatalf("got %q", got)
	}
	if got := shortLine("abc", 4); got != "abc" {
		t.Fatalf("got %q", got)
	}
}
