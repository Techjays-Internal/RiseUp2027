package pipeline

import (
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"infra-pilot/internal/config"
)

func TestParallelismFromConfig(t *testing.T) {
	p := New(&config.Config{}, "shop", io.Discard)
	if p.parallelism(0) != 30 || p.tf(io.Discard).Parallelism != 30 {
		t.Errorf("default -parallelism must stay 30")
	}
	if p.parallelism(10) != 10 {
		t.Errorf("destroy retries cap at 10")
	}
	p.Cfg.IaC.Parallelism = 6
	if p.parallelism(0) != 6 || p.parallelism(10) != 6 {
		t.Errorf("a lower configured value applies everywhere")
	}
	env := strings.Join(p.awsEnv(), " ")
	if os.Getenv("AWS_RETRY_MODE") == "" && !strings.Contains(env, "AWS_RETRY_MODE=adaptive") {
		t.Errorf("aws CLI calls get the retry settings: %s", env)
	}
}

func writeRun(t *testing.T, p *P, id, outcome string, pr *PRRecord) {
	t.Helper()
	if err := os.MkdirAll(p.RunDir(id), 0o755); err != nil {
		t.Fatal(err)
	}
	b, _ := json.Marshal(Run{ID: id, App: p.App, Kind: "deploy", Outcome: outcome, PR: pr})
	if err := os.WriteFile(filepath.Join(p.RunDir(id), "run.json"), b, 0o644); err != nil {
		t.Fatal(err)
	}
}

func TestPruneRunsRetention(t *testing.T) {
	p := newTestP(t)
	ids := []string{}
	for i := 1; i <= 9; i++ {
		ids = append(ids, fmt.Sprintf("2026120%dT100000Z", i))
	}
	for _, id := range ids {
		writeRun(t, p, id, "deployed and healthy", nil)
	}
	writeRun(t, p, ids[0], "awaiting approval", nil)                        // pending approval
	writeRun(t, p, ids[1], "deployed", &PRRecord{Number: 7, State: "OPEN"}) // open PR
	_ = os.Remove(filepath.Join(p.RunDir(ids[2]), "run.json"))              // in progress
	_ = os.MkdirAll(p.DeployDir(), 0o755)
	p.saveState(State{PlanRun: ids[3], VarFile: filepath.Join(p.RunDir(ids[3]), "images.tfvars.json")}) // reused by change detection
	_ = os.MkdirAll(p.activeDir(), 0o755)
	_ = os.WriteFile(filepath.Join(p.RunsDir(), "latest"), []byte(ids[8]), 0o644)

	p.Cfg.Runs.Keep = 0
	if d := p.pruneRuns(); len(d) != 0 {
		t.Fatalf("keep 0 keeps everything, deleted %v", d)
	}
	p.Cfg.Runs.Keep = 3
	deleted := p.pruneRuns()
	want := []string{ids[5], ids[4]}
	if strings.Join(deleted, ",") != strings.Join(want, ",") {
		t.Fatalf("deleted %v, want %v", deleted, want)
	}
	for _, id := range ids {
		_, err := os.Stat(p.RunDir(id))
		gone := errors.Is(err, os.ErrNotExist)
		if gone != (id == ids[4] || id == ids[5]) {
			t.Errorf("run %s gone=%v", id, gone)
		}
	}
	if _, err := os.Stat(p.activeDir()); err != nil {
		t.Error("the active-process directory is not a run")
	}
}

func TestSavePrunesFinishedRuns(t *testing.T) {
	p := newTestP(t)
	p.Cfg.Runs.Keep = 1
	writeRun(t, p, "20261201T100000Z", "destroyed", nil)
	writeRun(t, p, "20261202T100000Z", "deployed", nil)
	r := &Run{ID: "20261203T100000Z", App: p.App, Kind: "deploy", Outcome: "awaiting approval"}
	_ = os.MkdirAll(p.RunDir(r.ID), 0o755)
	if err := p.save(r); err != nil {
		t.Fatal(err)
	}
	if _, err := os.Stat(p.RunDir("20261201T100000Z")); err != nil {
		t.Fatal("no pruning while a run awaits approval")
	}
	r.Outcome = "deployed and healthy"
	if err := p.save(r); err != nil {
		t.Fatal(err)
	}
	for _, id := range []string{"20261201T100000Z", "20261202T100000Z"} {
		if _, err := os.Stat(p.RunDir(id)); !errors.Is(err, os.ErrNotExist) {
			t.Errorf("finished run %s beyond runs.keep should be removed", id)
		}
	}
	if _, err := p.LoadRun(""); err != nil {
		t.Errorf("the latest run must survive: %v", err)
	}
}
