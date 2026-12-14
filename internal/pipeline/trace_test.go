package pipeline

import (
	"context"
	"io"
	"path/filepath"
	"strings"
	"testing"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/config"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/prompts"
	"infra-pilot/internal/trace"
)

type traceLLM struct{}

func (traceLLM) Name() string { return "fake" }
func (traceLLM) Complete(context.Context, llm.Request) (*llm.Response, error) {
	return &llm.Response{Provider: "fake", Model: "m", InputTokens: 10, OutputTokens: 2}, nil
}

func TestRunTraceRecordsStagesModelCallsApprovalsAndOutcome(t *testing.T) {
	p := New(&config.Config{Root: t.TempDir()}, "shop", io.Discard).WithProvider(traceLLM{})
	ctx, tr := trace.With(context.Background())
	p.Trace = tr
	r, err := p.newRun("dev", "deploy")
	if err != nil {
		t.Fatal(err)
	}
	r.begin("review")
	prov, _ := p.provider()
	if _, err := prov.Complete(ctx, llm.Request{System: prompts.Review}); err != nil {
		t.Fatal(err)
	}
	r.end("review", "ok", "approve")
	p.Emit(Event{Kind: EventFixRound, Round: 1, Max: 2, Detail: "image tag"})
	traceApproval(ctx, &approval.Record{Method: "terminal", Approver: "neville", Reference: "plan"}, "approved", "")
	r.Outcome = "deployed"
	if err := p.save(r); err != nil {
		t.Fatal(err)
	}
	tr.Close()

	ev, err := trace.Read(filepath.Join(p.RunDir(r.ID), trace.File))
	if err != nil {
		t.Fatal(err)
	}
	var got []string
	for _, e := range ev {
		got = append(got, e.Type)
	}
	want := "run.start,stage.start,model.call,stage.end,fix.round,approval,run.end"
	if strings.Join(got, ",") != want {
		t.Fatalf("got %v, want %s", got, want)
	}
	if m := ev[2]; m.Purpose != "review" || m.Stage != "review" || m.InputTokens != 10 {
		t.Fatalf("model call: %+v", m)
	}
	if ev[5].Approver != "neville" || ev[6].Outcome != "deployed" || ev[0].RunKind != "deploy" {
		t.Fatalf("approval/outcome: %+v %+v", ev[5], ev[6])
	}
}
