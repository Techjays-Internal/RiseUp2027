package pipeline

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/config"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/memory"
	"infra-pilot/internal/remediate"
	"infra-pilot/internal/scan"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/trace"
)

// learning is the pipeline's connection to the experience memory. Memory problems never fail
// a run: they are reported as warnings and the run continues without lessons.
type learning struct {
	store  memory.Store
	opened bool
	runID  string
	used   map[string]bool // lesson ids injected into this run's prompts
}

// WithMemory injects a memory store (used by tests and hosted deployments).
func (p *P) WithMemory(st memory.Store) *P {
	p.mem().store, p.mem().opened = st, true
	return p
}

func (p *P) mem() *learning {
	if p.learn == nil {
		p.learn = &learning{used: map[string]bool{}}
	}
	return p.learn
}

// memoryStore opens the configured backend once.
func (p *P) memoryStore(ctx context.Context) memory.Store {
	m := p.mem()
	if m.opened {
		return m.store
	}
	m.opened = true
	if p.Cfg.Memory.Disabled {
		return nil
	}
	st, err := memory.Open(ctx, p.Cfg.MemoryURL())
	if err != nil {
		fmt.Fprintf(p.Out, "    warning: experience memory unavailable: %v\n", err)
		return nil
	}
	m.store = st
	return st
}

func (p *P) aiDraftPath() string { return filepath.Join(p.DeployDir(), "deploy.ai.yaml") }

// profileTags loads the saved application profile (if any) and derives tags.
func (p *P) profileTags() []string {
	b, err := os.ReadFile(filepath.Join(p.DeployDir(), "app-profile.json"))
	if err != nil {
		return nil
	}
	var prof scan.Profile
	if json.Unmarshal(b, &prof) != nil {
		return nil
	}
	return memory.TagsFromProfile(&prof)
}

func (p *P) runTags(s *spec.Spec) []string {
	return memory.NormTags(append(p.profileTags(), memory.TagsFromSpec(s)...))
}

// withLessons wraps the provider with the verified lessons for a stage and remembers which were used.
func (p *P) withLessons(ctx context.Context, prov llm.Provider, stage string, tags []string) llm.Provider {
	block := p.lessonsBlock(ctx, stage, tags)
	return memory.WithLessons(prov, block)
}

func (p *P) lessonsBlock(ctx context.Context, stage string, tags []string) string {
	st := p.memoryStore(ctx)
	if st == nil {
		return ""
	}
	block, ids := memory.ContextFor(ctx, st, tags, stage, 8, p.Cfg.Memory.MaxPromptChars)
	for _, id := range ids {
		p.mem().used[id] = true
	}
	if len(ids) > 0 {
		fmt.Fprintf(p.Out, "    [memory] %d verified lesson(s) applied to %s\n", len(ids), stage)
	}
	return block
}

// record stores an event for the current run (best effort).
func (p *P) record(ctx context.Context, e memory.Event) {
	st := p.memoryStore(ctx)
	if st == nil {
		return
	}
	e.App = p.App
	if e.RunID == "" {
		e.RunID = p.mem().runID
	}
	if _, err := st.Record(ctx, e); err != nil {
		fmt.Fprintf(p.Out, "    warning: could not record %s event: %v\n", e.Kind, err)
	}
}

// saveAIDraft keeps the AI's original deploy.yaml so later human corrections can be learned.
func (p *P) saveAIDraft() {
	if b, err := os.ReadFile(p.SpecPath()); err == nil {
		_ = os.WriteFile(p.aiDraftPath(), b, 0o600) // #nosec G703 -- deployments/<app>/deploy.ai.yaml, a fixed name in the deployment directory
	}
}

// recordSpecEdits diffs the AI draft against the current deploy.yaml and records each
// engineer correction once (deduplicated by content).
func (p *P) recordSpecEdits(ctx context.Context, s *spec.Spec) int {
	ai, err := os.ReadFile(p.aiDraftPath())
	if err != nil {
		return 0
	}
	cur, err := os.ReadFile(p.SpecPath())
	if err != nil {
		return 0
	}
	corrections, err := memory.DiffSpecs(ai, cur)
	if err != nil {
		return 0
	}
	tags := p.runTags(s)
	n := 0
	for _, c := range corrections {
		st := p.memoryStore(ctx)
		if st == nil {
			return 0
		}
		e := memory.Event{Kind: memory.KindSpecEdit, Key: memory.Key(p.App, "spec_edit", c.Path, c.Before, c.After), Tags: tags,
			Summary: fmt.Sprintf("engineer changed %s", c.Path), Data: map[string]string{"path": c.Path, "ai_draft": c.Before, "engineer": c.After}}
		e.App, e.RunID = p.App, p.mem().runID
		if ok, err := st.Record(ctx, e); err == nil && ok {
			n++
		}
	}
	if n > 0 {
		fmt.Fprintf(p.Out, "    [memory] learned from %d correction(s) you made to deploy.yaml\n", n)
	}
	return n
}

// recordRemediations stores each gate-remediation attempt.
func (p *P) recordRemediations(ctx context.Context, s *spec.Spec, attempts []remediate.Attempt) {
	for _, a := range attempts {
		ids := findingIDs(a.Findings)
		p.record(ctx, memory.Event{Kind: memory.KindGateRemediation, Tags: append(p.runTags(s), memory.FindingTags(ids)...),
			Summary: fmt.Sprintf("attempt %d fixing %s -> %s", a.N, strings.Join(ids, ","), a.Result),
			Data:    map[string]string{"findings": strings.Join(a.Findings, "; "), "notes": strings.Join(a.Notes, " ")}})
	}
}

// findingIDs extracts the finding id (second field: "<tool> <id> ...") from formatted findings.
func findingIDs(findings []string) []string {
	var ids []string
	for _, f := range findings {
		if parts := strings.Fields(f); len(parts) > 1 {
			ids = append(ids, strings.TrimSuffix(parts[1], ":"))
		}
	}
	return ids
}

// runSucceeded says whether a run counts as success for reinforcement.
func runSucceeded(r *Run) bool {
	switch r.Outcome {
	case "deployed and healthy", OutcomeUpToDate:
		return true
	case "awaiting approval":
		return r.Gates != nil && !r.Gates.Blocked
	}
	return false
}

// learnFromRun reinforces the lessons used by a successful run and distils new lessons from
// the run's events (one AI call, only when there are new events). Best effort.
func (p *P) learnFromRun(ctx context.Context, s *spec.Spec, r *Run) {
	st := p.memoryStore(ctx)
	if st == nil || r == nil || s == nil {
		return
	}
	success := runSucceeded(r)
	if success && len(p.mem().used) > 0 {
		var ids []string
		for id := range p.mem().used {
			ids = append(ids, id)
		}
		if promoted, err := memory.Reinforce(ctx, st, ids, r.ID, p.Cfg.Memory.PromoteAfter); err == nil && len(promoted) > 0 {
			fmt.Fprintf(p.Out, "    [memory] lesson(s) promoted to active: %s\n", strings.Join(promoted, ", "))
		}
	}
	if !p.Cfg.MemoryDistill() {
		return
	}
	events, err := st.Events(ctx, memory.EventQuery{RunID: r.ID})
	if err != nil || len(events) == 0 {
		return
	}
	prov, err := p.distillProvider()
	if err != nil {
		return
	}
	res, resp, err := memory.Distill(ctx, prov, st, r.ID, p.runTags(s), events, success, p.Cfg.Memory.PromoteAfter)
	if resp != nil {
		r.LLM = append(r.LLM, resp)
	}
	if err != nil {
		fmt.Fprintf(p.Out, "    warning: lesson distillation failed: %v\n", err)
		return
	}
	if len(res.New)+len(res.Reinforced) > 0 {
		fmt.Fprintf(p.Out, "    [memory] %d new candidate lesson(s), %d reinforced (see `infra-pilot lessons list`)\n", len(res.New), len(res.Reinforced))
	}
}

// distillProvider uses memory.model when set (a cheaper model), else the main provider.
func (p *P) distillProvider() (llm.Provider, error) {
	if p.Cfg.Memory.Model == "" || p.llmP != nil && isFake(p.llmP) {
		return p.provider()
	}
	c := p.Cfg.LLM
	c.Model = p.Cfg.Memory.Model
	c.Effort = "low"
	pr, err := llm.New(config.LLM(c))
	if err != nil {
		return nil, err
	}
	return trace.Model(retryLog(pr, p.Out), c.Effort), nil
}

// isFake reports whether a provider was injected (tests); injected providers are always used.
func isFake(pr llm.Provider) bool {
	return pr != nil && !strings.Contains(fmt.Sprintf("%T", pr), "llm.")
}

// recordApply stores the outcome of an approval/apply.
func (p *P) recordApply(ctx context.Context, s *spec.Spec, r *Run, err error) {
	p.mem().runID = r.ID
	switch {
	case errors.Is(err, approval.ErrDeclined):
		p.record(ctx, memory.Event{Kind: memory.KindApprovalDeclined, Tags: p.runTags(s), Summary: "engineer declined the plan",
			Data: map[string]string{"ai_recommendation": recommendation(r)}})
	case r.Approval != nil:
		data := map[string]string{"outcome": r.Outcome}
		var bad []string
		for _, c := range r.Health {
			if !c.OK {
				bad = append(bad, c.Service+": "+c.Detail)
			}
		}
		if len(bad) > 0 {
			data["unhealthy"] = strings.Join(bad, "; ")
		}
		if r.Diagnosis != nil {
			data["root_cause"] = r.Diagnosis.RootCause
			data["fix_type"] = r.Diagnosis.FixType
		}
		p.record(ctx, memory.Event{Kind: memory.KindApplyOutcome, Tags: p.runTags(s), Summary: r.Outcome, Data: data})
	}
}

func recommendation(r *Run) string {
	if r.Review != nil {
		return r.Review.Recommendation
	}
	return ""
}
