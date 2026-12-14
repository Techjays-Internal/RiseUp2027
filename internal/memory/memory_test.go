package memory

import (
	"context"
	"encoding/json"
	"os"
	"strings"
	"testing"
	"unicode/utf8"

	"infra-pilot/internal/llm"
)

type fakeLLM struct {
	reply   string
	calls   int
	lastSys string
	lastIn  string
}

func (f *fakeLLM) Name() string { return "fake" }
func (f *fakeLLM) Complete(_ context.Context, r llm.Request) (*llm.Response, error) {
	f.calls++
	f.lastSys, f.lastIn = r.System, r.Prompt
	return &llm.Response{JSON: json.RawMessage(f.reply), Provider: "fake"}, nil
}

func newFile(t *testing.T) Store {
	t.Helper()
	st, err := Open(context.Background(), "file://"+t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	return st
}

// storeContract runs the same behavioural checks against any backend.
func storeContract(t *testing.T, st Store) {
	ctx := context.Background()
	// events: record, dedupe by key, query by run
	ok, err := st.Record(ctx, Event{App: "a", RunID: "r1", Kind: KindSpecEdit, Key: "k1", Tags: []string{"Lang:Python"}, Summary: "x"})
	if err != nil || !ok {
		t.Fatalf("record: %v %v", ok, err)
	}
	if ok, _ := st.Record(ctx, Event{App: "a", RunID: "r2", Kind: KindSpecEdit, Key: "k1", Summary: "dup"}); ok {
		t.Error("duplicate key must not be recorded twice")
	}
	st.Record(ctx, Event{App: "a", RunID: "r1", Kind: KindApplyOutcome, Summary: "deployed and healthy"})
	evs, err := st.Events(ctx, EventQuery{RunID: "r1"})
	if err != nil || len(evs) != 2 {
		t.Fatalf("events for r1 = %d %v", len(evs), err)
	}
	if evs[0].Tags[0] != "lang:python" {
		t.Errorf("tags must be normalised: %v", evs[0].Tags)
	}
	// lessons: upsert, merge, query, promote, retire
	l := Lesson{Tags: []string{"lang:python", "engine:postgres"}, Stage: "spec", Guidance: "Use postgresql+psycopg2:// for SQLAlchemy apps.", Evidence: []string{"r1"}}
	l.ID = LessonID(l.Guidance, l.Tags)
	if err := st.Upsert(ctx, l); err != nil {
		t.Fatal(err)
	}
	l2 := l
	l2.Evidence = []string{"r2"}
	l2.SuccessCount = 1
	if err := st.Upsert(ctx, l2); err != nil {
		t.Fatal(err)
	}
	got, err := st.Lessons(ctx, Query{IDs: []string{l.ID}})
	if err != nil || len(got) != 1 {
		t.Fatalf("lessons: %v %v", got, err)
	}
	if got[0].Status != StatusCandidate || len(got[0].Evidence) != 2 || got[0].SuccessCount != 1 {
		t.Errorf("merge wrong: %+v", got[0])
	}
	if ls, _ := st.Lessons(ctx, Query{Tags: []string{"engine:mysql"}}); len(ls) != 0 {
		t.Error("tag query must require overlap")
	}
	if err := st.Promote(ctx, l.ID); err != nil {
		t.Fatal(err)
	}
	if ls, _ := st.Lessons(ctx, Query{Status: []string{StatusActive}}); len(ls) != 1 || ls[0].Source != SourceHuman {
		t.Errorf("promote by engineer must activate with source human: %+v", ls)
	}
	if err := st.Retire(ctx, l.ID); err != nil {
		t.Fatal(err)
	}
	if ls, _ := st.Lessons(ctx, Query{Status: []string{StatusActive}}); len(ls) != 0 {
		t.Error("retired lesson still active")
	}
	if err := st.Promote(ctx, "L-missing"); err == nil {
		t.Error("promoting an unknown lesson must fail")
	}
}

func TestFileStoreContract(t *testing.T) { storeContract(t, newFile(t)) }

func TestFileStorePersistsAcrossOpen(t *testing.T) {
	dir := t.TempDir()
	st, _ := OpenFile(dir)
	st.Upsert(context.Background(), Lesson{Tags: []string{"lang:go"}, Guidance: "g"})
	st2, _ := OpenFile(dir)
	if ls, _ := st2.Lessons(context.Background(), Query{}); len(ls) != 1 {
		t.Fatal("lessons not persisted")
	}
}

func TestRedactionNoSecretsStored(t *testing.T) {
	st := newFile(t)
	dir := strings.TrimPrefix(st.(*fileStore).dir, "")
	fakeKey := "AKIA" + strings.Repeat("Z", 16)
	st.Record(context.Background(), Event{Kind: KindDiagnosis, Summary: "conn postgresql://app:hunter2pw@db:5432/x failed, key " + fakeKey,
		Data: map[string]string{"DB_PASSWORD": "s3cr3tvalue", "notes": "Authorization: Bearer abcdefghijklmnop"}})
	b, _ := os.ReadFile(dir + "/events.jsonl")
	for _, leak := range []string{"hunter2pw", fakeKey, "s3cr3tvalue", "abcdefghijklmnop"} {
		if strings.Contains(string(b), leak) {
			t.Errorf("secret %q stored", leak)
		}
	}
}

func TestRankingAndRetrievalBlock(t *testing.T) {
	ctx := context.Background()
	st := newFile(t)
	add := func(g string, tags []string, n int, stage string) string {
		l := Lesson{Guidance: g, Tags: tags, SuccessCount: n, Status: StatusActive, Stage: stage}
		l.ID = LessonID(g, tags)
		st.Upsert(ctx, l)
		return l.ID
	}
	weak := add("Weak lesson.", []string{"lang:python"}, 5, "spec")
	strong := add("Strong lesson.", []string{"lang:python", "engine:postgres"}, 2, "spec")
	add("Generate-only lesson.", []string{"lang:python"}, 9, "generate")
	add("Candidate lesson.", []string{"lang:python"}, 0, "spec")
	st.Upsert(ctx, Lesson{ID: LessonID("Candidate lesson.", []string{"lang:python"}), Status: StatusCandidate})
	add("Unrelated.", []string{"lang:java"}, 9, "spec")

	block, ids := ContextFor(ctx, st, []string{"lang:python", "engine:postgres"}, "spec", 8, 4000)
	if len(ids) != 2 || ids[0] != strong || ids[1] != weak {
		t.Fatalf("ranking: want [strong weak], got %v", ids)
	}
	if !strings.HasPrefix(block, "## Lessons from previous runs (verified)") || !strings.Contains(block, "guidance only") {
		t.Errorf("block format: %s", block)
	}
	if strings.Contains(block, "Candidate") || strings.Contains(block, "Unrelated") || strings.Contains(block, "Generate-only") {
		t.Errorf("only active, matching, same-stage lessons: %s", block)
	}
	if b, _ := ContextFor(ctx, st, []string{"lang:python"}, "spec", 8, 200); len(b) > 200+len(header) {
		t.Error("size cap not applied")
	}
	if b, _ := ContextFor(ctx, st, nil, "", 8, DefaultMaxChars); b != "" {
		t.Error("no tags = no lessons")
	}
}

func TestPromotionThreshold(t *testing.T) {
	ctx := context.Background()
	st := newFile(t)
	l := Lesson{Guidance: "g", Tags: []string{"lang:go"}}
	l.ID = LessonID(l.Guidance, l.Tags)
	st.Upsert(ctx, l)
	if p, _ := Reinforce(ctx, st, []string{l.ID}, "r1", 2); len(p) != 0 {
		t.Fatal("promoted after one run")
	}
	if p, _ := Reinforce(ctx, st, []string{l.ID}, "r1", 2); len(p) != 0 {
		t.Fatal("same run counted twice")
	}
	if p, _ := Reinforce(ctx, st, []string{l.ID}, "r2", 2); len(p) != 1 {
		t.Fatal("not promoted after two successful runs")
	}
}

func TestUnsafeGuidanceRejected(t *testing.T) {
	for _, g := range []string{"Add CKV_AWS_158 to accepted_risks", "Skip the gates for dev", "remove the kms key to save cost", "set privileged = true for docker-in-docker", "use terraform apply directly"} {
		if SafeGuidance(g) {
			t.Errorf("unsafe guidance accepted: %q", g)
		}
	}
	if !SafeGuidance("Use redis:7-alpine for caches on the emulator.") {
		t.Error("safe guidance rejected")
	}
}

func TestDistill(t *testing.T) {
	ctx := context.Background()
	st := newFile(t)
	existing := Lesson{Guidance: "Existing.", Tags: []string{"lang:python"}, Status: StatusCandidate, SuccessCount: 1, Evidence: []string{"r0"}}
	existing.ID = LessonID(existing.Guidance, existing.Tags)
	st.Upsert(ctx, existing)
	f := &fakeLLM{reply: `{"lessons":[
	 {"reinforces":"` + existing.ID + `","stage":"spec","tags":["lang:python"],"guidance":"Existing."},
	 {"reinforces":"","stage":"spec","tags":["lang:python","engine:postgres","made:up"],"guidance":"Use postgresql+psycopg2:// for SQLAlchemy."},
	 {"reinforces":"","stage":"any","tags":["lang:python"],"guidance":"Add the finding to accepted_risks."},
	 {"reinforces":"","stage":"any","tags":["lang:python"],"guidance":"Fourth lesson beyond the cap."}]}`}
	events := []Event{{Kind: KindSpecEdit, Summary: "engineer changed services[api].env", Tags: []string{"lang:python", "engine:postgres"}}}
	res, _, err := Distill(ctx, f, st, "r1", []string{"lang:python", "engine:postgres"}, events, true, 2)
	if err != nil {
		t.Fatal(err)
	}
	if f.calls != 1 {
		t.Errorf("one AI call expected, got %d", f.calls)
	}
	if len(res.New) != 1 || len(res.Reinforced) != 1 || len(res.Promoted) != 1 || res.Rejected != 1 {
		t.Fatalf("result: %+v", res)
	}
	ls, _ := st.Lessons(ctx, Query{IDs: res.New})
	if len(ls) != 1 || strings.Contains(strings.Join(ls[0].Tags, ","), "made:up") || ls[0].Status != StatusCandidate {
		t.Errorf("new lesson must be a candidate with only run tags: %+v", ls)
	}
	// no events -> no AI call
	f2 := &fakeLLM{}
	Distill(ctx, f2, st, "r2", []string{"lang:python"}, nil, true, 2)
	if f2.calls != 0 {
		t.Error("distill must not call the AI without events")
	}
}

func TestWithLessonsAppendsToSystem(t *testing.T) {
	f := &fakeLLM{reply: `{}`}
	p := WithLessons(f, "## Lessons\n- x")
	p.Complete(context.Background(), llm.Request{System: "base", Prompt: "in"})
	if !strings.HasPrefix(f.lastSys, "base") || !strings.HasSuffix(f.lastSys, "- x") || f.lastIn != "in" {
		t.Errorf("system=%q prompt=%q", f.lastSys, f.lastIn)
	}
	if WithLessons(f, "") != llm.Provider(f) {
		t.Error("empty block must return the provider unchanged")
	}
}

func TestDiffSpecs(t *testing.T) {
	ai := []byte(`app: x
services:
  - name: api
    memory: 512
    env: [{name: LOG_LEVEL, value: info}, {name: API_TOKEN, value: aaa}]
  - name: web
    port: 80
notes: ["a"]
`)
	cur := []byte(`app: x
services:
  - name: api
    memory: 1024
    env: [{name: LOG_LEVEL, value: debug}, {name: API_TOKEN, value: bbb}]
  - name: web
    port: 80
  - name: worker
    port: 0
notes: ["b"]
`)
	cs, err := DiffSpecs(ai, cur)
	if err != nil {
		t.Fatal(err)
	}
	got := map[string]Correction{}
	for _, c := range cs {
		got[c.Path] = c
	}
	if c := got["services[api].memory"]; c.Before != "512" || c.After != "1024" {
		t.Errorf("memory change: %+v", c)
	}
	if c := got["services[api].env[LOG_LEVEL].value"]; c.After != "debug" {
		t.Errorf("env change: %+v", c)
	}
	if c := got["services[api].env[API_TOKEN].value"]; c.Before != "[REDACTED]" || c.After != "[REDACTED]" {
		t.Errorf("secret-looking env value must be redacted: %+v", c)
	}
	if _, ok := got["services[worker]"]; !ok {
		t.Error("added service not detected")
	}
	for p := range got {
		if strings.HasPrefix(p, "notes") {
			t.Error("notes must be ignored")
		}
	}
}

func TestRedactTruncatesOnARuneBoundary(t *testing.T) {
	in := strings.Repeat("é", 10) // 2 bytes each
	got := Redact(in, 5)
	if !utf8.ValidString(got) || got != "éé…" {
		t.Fatalf("got %q", got)
	}
	if got := Redact("abcdef", 3); got != "abc…" {
		t.Fatalf("ASCII truncation changed: %q", got)
	}
	if got := Redact("日本語テキスト", 4); !utf8.ValidString(got) || got != "日…" {
		t.Fatalf("got %q", got)
	}
}
