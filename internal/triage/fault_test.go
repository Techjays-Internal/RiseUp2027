package triage

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"infra-pilot/internal/runbook"
	"infra-pilot/internal/spec"
)

// Moved from cmd/infra-pilot/triage_test.go with the fault orchestration (QUAL-09).

func TestFaultService(t *testing.T) {
	s := &spec.Spec{App: "shop", Environment: "dev", Target: spec.Target{Cloud: "aws", Runtime: "serverless-container"},
		Services: []spec.Service{{Name: "api"}, {Name: "web"}, {Name: "fn", Runtime: "function"}}}
	ecs := runbook.GetScenario("ecs-scale-zero")
	if _, err := faultService(s, ecs, ""); err == nil || !strings.Contains(err.Error(), "--service") {
		t.Errorf("several candidates need --service: %v", err)
	}
	if got, err := faultService(s, ecs, "web"); err != nil || got != "web" {
		t.Errorf("explicit service: %q %v", got, err)
	}
	if _, err := faultService(s, ecs, "fn"); err == nil {
		t.Error("a function is not an ECS service")
	}
	if _, err := faultService(s, runbook.GetScenario("k8s-scale-zero"), ""); err == nil {
		t.Error("no kubernetes service")
	}
	llm := &spec.Spec{App: "llm", Environment: "dev", Target: s.Target, Services: []spec.Service{{Name: "gateway"}, {Name: "model"}}}
	if got, err := faultService(llm, runbook.GetScenario("model-down"), ""); err != nil || got != "model" {
		t.Errorf("model-down picks the only model server service: %q %v", got, err)
	}
	if _, err := faultService(llm, ecs, ""); err == nil || !strings.Contains(err.Error(), "--service") {
		t.Errorf("a generic scenario still needs --service with two services: %v", err)
	}
	s.Services = s.Services[:1]
	if got, err := faultService(s, ecs, ""); err != nil || got != "api" {
		t.Errorf("single candidate: %q %v", got, err)
	}
	s.Environment = "prod"
	if _, err := faultService(s, ecs, "api"); err == nil {
		t.Error("prod must be refused")
	}
}

// PERF-01/SEC-15/PERF-02: fault run directories are owner-only and never shared; result.json is
// written atomically and owner-only.
func TestFaultRunDirAndResult(t *testing.T) {
	runs := filepath.Join(t.TempDir(), "runs", "shop")
	at := time.Date(2026, 12, 14, 9, 0, 0, 0, time.UTC)
	id1, dir1, err := faultRunDir(runs, at)
	if err != nil {
		t.Fatal(err)
	}
	id2, dir2, err := faultRunDir(runs, at)
	if err != nil {
		t.Fatal(err)
	}
	if id1 != "fault-20261214T090000Z" || id2 != "fault-20261214T090000Z-2" || dir1 == dir2 {
		t.Fatalf("ids %s %s", id1, id2)
	}
	if st, _ := os.Stat(dir1); st.Mode().Perm() != 0o700 {
		t.Fatalf("dir perm %v", st.Mode().Perm())
	}
	if err := writeFaultResult(dir1, map[string]any{"scenario": "x"}); err != nil {
		t.Fatal(err)
	}
	st, err := os.Stat(filepath.Join(dir1, "result.json"))
	if err != nil || st.Mode().Perm() != 0o600 {
		t.Fatalf("result.json: %v %v", st, err)
	}
	if err := writeFaultResult(filepath.Join(dir1, "missing"), map[string]any{}); err == nil {
		t.Fatal("want an error for an unwritable record")
	}
}
