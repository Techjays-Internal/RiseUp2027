package pipeline

import (
	"io"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"

	"infra-pilot/internal/config"
)

func TestLatestNeverMovesBackwards(t *testing.T) {
	p := New(&config.Config{Root: t.TempDir()}, "app", io.Discard)
	for _, id := range []string{"20261202T000002Z", "20261202T000001Z"} {
		if err := os.MkdirAll(p.RunDir(id), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := p.save(&Run{ID: id}); err != nil {
			t.Fatal(err)
		}
	}
	b, _ := os.ReadFile(filepath.Join(p.RunsDir(), "latest"))
	if strings.TrimSpace(string(b)) != "20261202T000002Z" {
		t.Fatalf("latest moved back to an older run: %s", b)
	}
}

func TestMaxRemediationsOverride(t *testing.T) {
	two, zero := 2, 0
	p := New(&config.Config{Remediation: config.Remediation{MaxAttempts: &two}}, "app", io.Discard)
	if p.maxRemediations() != 2 {
		t.Error("config value not used")
	}
	p.MaxRemediations = 0
	if p.maxRemediations() != 0 {
		t.Error("CLI 0 must disable remediation")
	}
	p = New(&config.Config{Remediation: config.Remediation{MaxAttempts: &zero}}, "app", io.Discard)
	if p.maxRemediations() != 0 {
		t.Error("config 0 must disable remediation")
	}
}

func TestPlatformTargetsSkipWorkloadsOnly(t *testing.T) {
	root := t.TempDir()
	p := &P{Cfg: &config.Config{Root: root}, App: "shop"}
	dir := p.TFDir()
	os.MkdirAll(dir, 0o755)
	main := `module "network" {
  source = "../../../modules/aws/vpc-network"
}
module "cluster" {
  source = "../../../modules/aws/eks-cluster"
}
module "vote" {
  source = "../../../modules/aws/eks-workload"
}
module "kms" {
  source = "../../../modules/aws/kms-key"
}`
	os.WriteFile(filepath.Join(dir, "main.tf"), []byte(main), 0o644)
	got := p.platformTargets("cluster")
	for _, want := range []string{"module.network", "module.cluster", "module.kms"} {
		if !slices.Contains(got, want) {
			t.Errorf("missing %s in %v", want, got)
		}
	}
	if slices.Contains(got, "module.vote") {
		t.Errorf("workloads must wait for stage 2: %v", got)
	}
}
