package pipeline

import (
	"context"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/trace"
)

// traceEvent records pipeline progress in the run trace (trace.jsonl): a new run opens its
// trace, stages and self-healing rounds become trace lines. Model and tool calls are traced
// through the context (trace.Model, execx observer).
func (p *P) traceEvent(e Event) {
	t := p.Trace
	if t == nil {
		return
	}
	switch e.Kind {
	case EventRunStarted:
		if e.RunID != "" {
			t.Open(p.RunDir(e.RunID), e.RunID, e.RunKind)
		}
	case EventStageBegin:
		t.StageStart(e.Stage.Name)
	case EventStageEnd:
		t.StageEnd(e.Stage.Name, e.Stage.Status, e.Stage.Detail, e.Stage.Duration)
	case EventFixRound:
		t.FixRound(e.Round, e.Max, e.Detail)
	}
}

// traceApproval records an approval decision in the run trace.
func traceApproval(ctx context.Context, rec *approval.Record, decision, detail string) {
	t := trace.From(ctx)
	if rec == nil {
		t.Approval("", "", decision, detail)
		return
	}
	if detail == "" {
		detail = rec.Reference
	}
	t.Approval(rec.Method, rec.Approver, decision, detail)
}
