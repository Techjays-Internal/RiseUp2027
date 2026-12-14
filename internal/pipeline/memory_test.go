package pipeline

import (
	"context"
	"encoding/json"
	"io"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"infra-pilot/internal/config"
	"infra-pilot/internal/gates"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/memory"
	"infra-pilot/internal/spec"
)

type memFake struct {
	calls   int
	systems []string
}

func (f *memFake) Name() string { return "fake" }
func (f *memFake) Complete(_ context.Context, r llm.Request) (*llm.Response, error) {
	f.calls++
	f.systems = append(f.systems, r.System)
	return &llm.Response{JSON: json.RawMessage(`{"lessons":[{"reinforces":"","stage":"spec","tags":["engine:postgres"],"guidance":"Size the API service at cpu 512 / memory 1024."}]}`), Provider: "fake"}, nil
}

func testSpec() *spec.Spec {
	return &spec.Spec{APIVersion: spec.APIVersion, App: "app", Environment: "dev",
		Target:     spec.Target{Cloud: "aws", Runtime: "serverless-container"},
		Datastores: []spec.Datastore{{Name: "db", Engine: "postgres", Version: "19", Mode: "managed"}}}
}

// The pipeline learns from an engineer's correction to deploy.yaml, distils a lesson,
// and a later run's prompts carry it once it is verified.
func TestPipelineLearnsFromSpecEdits(t *testing.T) {
	ctx := context.Background()
	root := t.TempDir()
	st, _ := memory.OpenFile(filepath.Join(root, "mem"))
	f := &memFake{}
	p := New(&config.Config{Root: root, Memory: config.Memory{PromoteAfter: 2, MaxPromptChars: 4000}}, "app", io.Discard).WithProvider(f).WithMemory(st)
	os.MkdirAll(p.DeployDir(), 0o755)
	os.WriteFile(p.SpecPath(), []byte("app: app\nservices:\n  - name: api\n    memory: 512\n"), 0o644)
	p.saveAIDraft()
	os.WriteFile(p.SpecPath(), []byte("app: app\nservices:\n  - name: api\n    memory: 1024\n"), 0o644) // engineer edit

	s := testSpec()
	p.mem().runID = "r1"
	if n := p.recordSpecEdits(ctx, s); n != 1 {
		t.Fatalf("recorded %d corrections, want 1", n)
	}
	if n := p.recordSpecEdits(ctx, s); n != 0 {
		t.Fatal("the same correction must be recorded once")
	}
	r := &Run{ID: "r1", Outcome: "awaiting approval", Gates: &gates.Report{}}
	p.learnFromRun(ctx, s, r)
	if f.calls != 1 {
		t.Fatalf("distillation calls = %d, want 1", f.calls)
	}
	ls, _ := st.Lessons(ctx, memory.Query{})
	if len(ls) != 1 || ls[0].Status != memory.StatusCandidate {
		t.Fatalf("want one candidate lesson, got %+v", ls)
	}
	// candidates are not used in prompts
	if b := p.lessonsBlock(ctx, "spec", []string{"engine:postgres"}); b != "" {
		t.Fatal("candidate lesson must not reach prompts")
	}
	// engineer approves -> next run's spec prompt carries it, and success reinforces it
	st.Promote(ctx, ls[0].ID)
	p2 := New(p.Cfg, "app", io.Discard).WithProvider(f).WithMemory(st)
	wrapped := p2.withLessons(ctx, f, "spec", []string{"engine:postgres"})
	wrapped.Complete(ctx, llm.Request{System: "base"})
	if last := f.systems[len(f.systems)-1]; !strings.Contains(last, "Size the API service") {
		t.Fatalf("lesson not injected: %s", last)
	}
	p2.mem().runID = "r2"
	p2.learnFromRun(ctx, s, &Run{ID: "r2", Outcome: "awaiting approval", Gates: &gates.Report{}})
	ls, _ = st.Lessons(ctx, memory.Query{IDs: []string{ls[0].ID}})
	if ls[0].SuccessCount != 2 {
		t.Errorf("successful run using the lesson must reinforce it: %+v", ls[0])
	}
}

func TestBlockedRunDoesNotReinforce(t *testing.T) {
	ctx := context.Background()
	st, _ := memory.OpenFile(t.TempDir())
	l := memory.Lesson{Guidance: "g", Tags: []string{"engine:postgres"}, Status: memory.StatusActive}
	l.ID = memory.LessonID(l.Guidance, l.Tags)
	st.Upsert(ctx, l)
	p := New(&config.Config{Root: t.TempDir(), Memory: config.Memory{PromoteAfter: 2, MaxPromptChars: 4000}}, "app", io.Discard).WithProvider(&memFake{}).WithMemory(st)
	p.lessonsBlock(ctx, "spec", []string{"engine:postgres"})
	p.learnFromRun(ctx, testSpec(), &Run{ID: "r1", Outcome: "blocked", Gates: &gates.Report{Blocked: true}})
	ls, _ := st.Lessons(ctx, memory.Query{IDs: []string{l.ID}})
	if ls[0].SuccessCount != 0 {
		t.Error("a blocked run must not reinforce lessons")
	}
}

func TestMemoryDisabled(t *testing.T) {
	p := New(&config.Config{Root: t.TempDir(), Memory: config.Memory{Disabled: true}}, "app", io.Discard)
	if p.memoryStore(context.Background()) != nil {
		t.Fatal("disabled memory must not open a store")
	}
}
