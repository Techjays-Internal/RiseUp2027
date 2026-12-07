// Package triage is the alert-triage agent: it re-runs the deployment's checks, collects
// evidence (events, stopped tasks, logs, metrics, the last deploy), asks the AI for a root cause
// and ONE runbook proposal, applies the runbook policy, asks for approval, executes the
// runbook's built-in actions, re-verifies with the same checks and records everything in
// .infra-pilot/runs/<app>/triage-<timestamp>/.
//
// The AI never acts: it can only name a runbook from the catalogue and its bounded parameters.
// The policy rejects anything outside the catalogue's limits, and nothing runs without an
// approval (a human, an explicit delegation, or a safe runbook in dev when configured).
package triage

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"time"

	"infra-pilot/internal/agent"
	"infra-pilot/internal/approval"
	"infra-pilot/internal/health"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/memory"
	"infra-pilot/internal/prompts"
	"infra-pilot/internal/runbook"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/trace"
)

// Request is what the approver sees and approves.
type Request struct {
	Base    approval.Record // run, app, environment and the fingerprint of the exact steps
	Summary string          // the proposal as shown in the terminal
	// RootCause is the AI's root cause; the terminal shows it before the summary, a full-screen
	// approval (which replaces the log) should show it with the summary.
	RootCause string
	Runbook   *runbook.Runbook
	Params    string
	Steps     []runbook.Planned
	Dir       string // the triage directory (evidence.md, proposal.json)
}

// ApproveFunc obtains a human or delegated approval. It shows req.Summary itself (terminal
// prompt, TUI screen or delegation notice) and returns an error when not approved.
type ApproveFunc func(ctx context.Context, req Request) (*approval.Record, error)

// Triage holds the dependencies of one triage. Everything that touches the outside world is
// injected, so the whole flow is unit-tested with fakes.
type Triage struct {
	App       string
	Spec      *spec.Spec
	Catalogue *runbook.Catalogue
	LLM       llm.Provider
	Exec      *runbook.Exec
	// Check runs the deployment's health and route checks, waiting up to wait for them to pass.
	Check func(ctx context.Context, wait time.Duration) []health.Check
	// LastDeploy describes the most recent applied deploy and when it happened.
	LastDeploy string
	Approve    ApproveFunc
	// AutoApproveSafeInDev is config runbooks.auto_approve_safe_in_dev.
	AutoApproveSafeInDev bool
	RunsDir              string    // .infra-pilot/runs/<app>
	UI                   io.Writer // concise lines for the engineer
	Record               func(ctx context.Context, e memory.Event)
	// Stage reports stage progress (infra-pilot ui); optional.
	Stage func(name, status, detail string, begin bool)
	Now   func() time.Time
	// BeforeWait and AfterWait bound the checks before (the service is failing: do not wait
	// long) and after the runbook (give the service time to recover). Defaults 20s and 4m.
	BeforeWait, AfterWait time.Duration
	// InvestigateSteps bounds the read-only investigation loop that runs after the standard
	// evidence and before the root cause (config runbooks.investigate_steps; 0 = off).
	InvestigateSteps int
}

// AIProposal is the AI's answer.
type AIProposal struct {
	RootCause      string   `json:"root_cause"`
	Evidence       []string `json:"evidence"`
	RunbookID      string   `json:"runbook_id"`
	Params         []NV     `json:"params"`
	ExpectedEffect string   `json:"expected_effect"`
	Confidence     string   `json:"confidence"`
	Reasoning      string   `json:"reasoning"`
}

// NV is one parameter as the AI returns it.
type NV struct {
	Name  string `json:"name"`
	Value string `json:"value"`
}

// None is the runbook id the AI uses when no runbook fits.
const None = "none"

// Result is result.json.
type Result struct {
	ID          string               `json:"id"`
	App         string               `json:"app"`
	Environment string               `json:"environment"`
	Started     time.Time            `json:"started"`
	Finished    time.Time            `json:"finished"`
	Before      []health.Check       `json:"before"`
	After       []health.Check       `json:"after,omitempty"`
	Proposal    *AIProposal          `json:"proposal,omitempty"`
	Policy      string               `json:"policy,omitempty"` // executable | rejected: <reason>
	Runbook     string               `json:"runbook,omitempty"`
	Params      string               `json:"params,omitempty"`
	Approval    *approval.Record     `json:"approval,omitempty"`
	Steps       []runbook.StepResult `json:"steps,omitempty"`
	Healed      bool                 `json:"healed"`
	Outcome     string               `json:"outcome"`
	LLM         *llm.Response        `json:"llm_call,omitempty"`
	// Investigation is the read-only tool loop's transcript and findings (investigation.md).
	Investigation *agent.Outcome `json:"investigation,omitempty"`
	Dir           string         `json:"-"`
}

func (t *Triage) now() time.Time {
	if t.Now != nil {
		return t.Now()
	}
	return time.Now()
}

func (t *Triage) say(f string, a ...any) {
	if t.UI != nil {
		fmt.Fprintf(t.UI, f+"\n", a...)
	}
}

func (t *Triage) stage(name, status, detail string) {
	mark := map[string]string{"ok": "✓", "failed": "✗", "skipped": "–"}[status]
	if mark == "" {
		mark = "•"
	}
	t.say("  %s %-9s %s", mark, name, detail)
	if t.Stage != nil {
		t.Stage(name, status, detail, false)
	}
}

func (t *Triage) begin(name string) {
	if t.Stage != nil {
		t.Stage(name, "", "", true)
	}
}

// AppOf returns what the runbook policy needs to know about the deployment.
func AppOf(s *spec.Spec) runbook.App {
	app := runbook.App{Name: s.App, Cloud: s.Target.Cloud, Environment: s.Environment, Services: map[string]string{}}
	for _, sv := range s.Services {
		app.Services[sv.Name] = s.EffectiveRuntime(sv)
	}
	return app
}

// Run triages the app once. The returned error says why the app was not healed (nil when it is
// healthy, before or after the runbook); the Result is always returned and saved.
func (t *Triage) Run(ctx context.Context) (*Result, error) {
	start := t.now().UTC()
	id := "triage-" + start.Format("20060102T150405Z")
	dir := filepath.Join(t.RunsDir, id)
	if err := os.MkdirAll(dir, 0o700); err != nil {
		return nil, err
	}
	res := &Result{ID: id, App: t.App, Environment: t.Spec.Environment, Started: start, Dir: dir}
	tr := trace.From(ctx)
	tr.Open(dir, id, "triage")
	defer func() { tr.Outcome(id, res.Outcome) }()
	alog, err := os.OpenFile(filepath.Join(dir, "actions.log"), os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o600) // #nosec G304 -- dir is the triage run directory created above
	if err != nil {
		return nil, err
	}
	defer alog.Close()
	ex := *t.Exec // per-triage copy: every command of this triage goes to its actions.log
	ex.Log = alog
	t.Exec = &ex

	err = t.run(ctx, res)
	res.Finished = t.now().UTC()
	if serr := writeJSON(filepath.Join(dir, "result.json"), res); serr != nil && err == nil {
		err = serr
	}
	t.remember(ctx, res, err)
	return res, err
}

func (t *Triage) run(ctx context.Context, res *Result) error {
	// 1. Checks: the same health and route checks as after a deploy.
	t.begin("checks")
	res.Before = t.Check(ctx, orDefault(t.BeforeWait, 20*time.Second))
	healthy, total, bad := tally(res.Before)
	failing := failingServices(t.Spec, res.Before)
	if healthy == total {
		res.Healed, res.Outcome = true, "healthy: nothing to triage"
		t.stage("checks", "ok", fmt.Sprintf("%d/%d healthy: nothing to triage", healthy, total))
		_ = os.WriteFile(filepath.Join(res.Dir, "evidence.md"), []byte(t.evidenceMD(res, "", "")), 0o600)
		return nil
	}
	t.stage("checks", "failed", fmt.Sprintf("%d/%d healthy · unhealthy: %s", healthy, total, strings.Join(bad, ", ")))

	// 2. Evidence (read-only). A failing LLM gateway brings in its model servers' evidence.
	t.begin("evidence")
	failing = withLLMUpstreams(t.Spec, failing)
	ev := t.collect(ctx, failing)
	md := t.evidenceMD(res, ev, t.LastDeploy)
	if err := os.WriteFile(filepath.Join(res.Dir, "evidence.md"), []byte(md), 0o600); err != nil {
		return err
	}
	t.stage("evidence", "ok", fmt.Sprintf("%d service(s): %s", len(failing), filepath.Join(res.Dir, "evidence.md")))

	// 2b. Investigation: the AI may call read-only tools to dig further (bounded steps). It
	// cannot change anything; its findings are added to the evidence for the root cause.
	if t.InvestigateSteps > 0 {
		t.begin("investigate")
		inv, ierr := t.investigate(ctx, md)
		res.Investigation = inv
		switch {
		case ierr != nil:
			t.stage("investigate", "failed", ierr.Error()+" (continuing with the standard evidence)")
		default:
			md += "\n# Investigation (read-only tool calls by the AI)\n" + agent.Transcript(inv)
			_ = os.WriteFile(filepath.Join(res.Dir, "investigation.md"), []byte(agent.Transcript(inv)), 0o600)
			t.stage("investigate", "ok", fmt.Sprintf("%d step(s), %d tool error(s), stopped by %s", len(inv.Steps), inv.ToolErrors, inv.StoppedBy))
		}
	}

	// 3. The AI's root cause and one proposal, constrained to the runbooks valid for this app.
	t.begin("triage")
	app := AppOf(t.Spec)
	eligible := t.Catalogue.Eligible(app)
	prop, resp, err := t.ask(ctx, md, eligible)
	res.LLM = resp
	if err != nil {
		res.Outcome = "triage failed: " + firstLine(err.Error())
		t.stage("triage", "failed", err.Error())
		return err
	}
	res.Proposal = prop
	t.stage("triage", "ok", fmt.Sprintf("%s (confidence %s)", prop.RunbookID, prop.Confidence))
	t.say("\n  Root cause  %s", prop.RootCause)
	for _, e := range prop.Evidence {
		t.say("              • %s", e)
	}

	if prop.RunbookID == None {
		res.Policy, res.Outcome = "none proposed", "no runbook proposed: "+prop.Reasoning
		_ = t.saveProposal(res, nil)
		t.say("  Proposal    none: %s\n", prop.Reasoning)
		return fmt.Errorf("no runbook fits; services still unhealthy (see %s)", filepath.Join(res.Dir, "evidence.md"))
	}

	// 4. Policy: in the catalogue, valid for this runtime and environment, parameters in limits.
	params := map[string]string{}
	for _, p := range prop.Params {
		if _, dup := params[p.Name]; dup {
			res.Policy = "rejected: parameter " + p.Name + " given twice"
			_ = t.saveProposal(res, nil)
			return t.rejected(res, &runbook.PolicyError{Reason: "parameter " + p.Name + " given twice"})
		}
		params[p.Name] = p.Value
	}
	resolved, err := t.Catalogue.Check(app, runbook.Proposal{RunbookID: prop.RunbookID, Params: params})
	if err != nil {
		res.Policy = "rejected: " + strings.TrimPrefix(err.Error(), "rejected by runbook policy: ")
		_ = t.saveProposal(res, nil)
		return t.rejected(res, err)
	}
	res.Policy, res.Runbook, res.Params = "executable", resolved.Runbook.ID, resolved.ParamsText()

	// 5. Prepare: read the current state and describe exactly what each step will change.
	steps, err := runbook.Prepare(ctx, t.Exec, resolved)
	if err != nil {
		res.Outcome = "runbook cannot run: " + firstLine(err.Error())
		_ = t.saveProposal(res, nil)
		t.say("  ✗ %s cannot run: %v", resolved.Runbook.ID, err)
		return fmt.Errorf("runbook %s cannot run: %w", resolved.Runbook.ID, err)
	}
	if err := t.saveProposal(res, steps); err != nil {
		return err
	}

	// 6. Approval, bound to the exact steps.
	base := approval.Record{RunID: res.ID, App: t.App, Environment: t.Spec.Environment,
		Fingerprint: fingerprint(resolved, steps), Recommendation: resolved.Runbook.ID + " " + resolved.ParamsText()}
	summary := t.summary(prop, resolved, steps)
	rec, err := t.approve(ctx, Request{Base: base, Summary: summary, RootCause: prop.RootCause, Runbook: resolved.Runbook, Params: resolved.ParamsText(), Steps: steps, Dir: res.Dir})
	if err != nil {
		res.Outcome = "not approved: " + err.Error()
		trace.From(ctx).Approval("", "", "declined", err.Error())
		t.say("  ✗ not approved: %v", err)
		return fmt.Errorf("runbook not approved: %w", err)
	}
	res.Approval = rec
	trace.From(ctx).Approval(rec.Method, rec.Approver, "approved", rec.Reference)
	if err := approval.Save(filepath.Join(res.Dir, "approval.json"), rec); err != nil {
		return err
	}
	if err := approval.Verify(rec, fingerprint(resolved, steps)); err != nil {
		res.Outcome = err.Error()
		return err
	}

	// 7. Execute the built-in actions.
	t.begin("runbook")
	t.say("\n  Approved by %s (%s). Running %s…", rec.Approver, rec.Method, resolved.Runbook.ID)
	res.Steps, err = runbook.Execute(ctx, t.Exec, steps)
	for i, s := range res.Steps {
		t.say("    %d. %-9s %s %s", i+1, s.Status, s.Action, s.Detail)
	}
	if err != nil {
		t.stage("runbook", "failed", err.Error())
	} else {
		t.stage("runbook", "ok", fmt.Sprintf("%d step(s)", len(res.Steps)))
	}

	// 8. Re-verify with the same checks, whatever happened, and report before/after.
	t.begin("re-verify")
	res.After = t.Check(ctx, orDefault(t.AfterWait, 4*time.Minute))
	ah, at, abad := tally(res.After)
	res.Healed = ah == at
	detail := fmt.Sprintf("%d/%d healthy (before %d/%d)", ah, at, healthy, total)
	if !res.Healed {
		detail += " · still unhealthy: " + strings.Join(abad, ", ")
	}
	t.stage("re-verify", map[bool]string{true: "ok", false: "failed"}[res.Healed], detail)
	switch {
	case err != nil:
		res.Outcome = "runbook failed: " + firstLine(err.Error())
		return err
	case res.Healed:
		res.Outcome = "healed by " + resolved.Runbook.ID
		return nil
	}
	res.Outcome = "runbook ran; still unhealthy: " + strings.Join(abad, ", ")
	return fmt.Errorf("%s ran but %s still unhealthy (see %s)", resolved.Runbook.ID, strings.Join(abad, ", "), res.Dir)
}

func (t *Triage) rejected(res *Result, err error) error {
	res.Outcome = res.Policy
	t.say("  ✗ %v", err)
	return err
}

// approve: a safe runbook in dev may be approved automatically when the engineer opted in;
// everything else goes to a human or an explicit delegation.
func (t *Triage) approve(ctx context.Context, req Request) (*approval.Record, error) {
	if t.AutoApproveSafeInDev && req.Runbook.Risk == runbook.RiskSafe && req.Base.Environment == "dev" {
		t.say("%s", req.Summary)
		rec := req.Base
		rec.Approver = "infra-pilot (auto)"
		rec.Method = approval.MethodAutoRunbook
		rec.ApprovedAt = t.now().UTC()
		rec.Reference = "risk: safe runbook in dev; runbooks.auto_approve_safe_in_dev is true"
		t.say("\n  Approved automatically: %s", rec.Reference)
		return &rec, nil
	}
	if t.Approve == nil {
		return nil, errors.New("no approver available")
	}
	return t.Approve(ctx, req)
}

// fingerprint binds an approval to the runbook, its values and the prepared step descriptions
// (which name the concrete revisions and counts), the way a plan fingerprint binds a deploy.
func fingerprint(r *runbook.Resolved, steps []runbook.Planned) string {
	h := sha256.New()
	fmt.Fprintf(h, "%s\n%s\n", r.Runbook.ID, r.ParamsText())
	for _, s := range steps {
		fmt.Fprintf(h, "%s\n%s\n", s.Action, s.Description)
	}
	return hex.EncodeToString(h.Sum(nil))
}

func (t *Triage) summary(p *AIProposal, r *runbook.Resolved, steps []runbook.Planned) string {
	var b strings.Builder
	fmt.Fprintf(&b, "\n  Runbook     %s (risk: %s) %s\n", r.Runbook.ID, r.Runbook.Risk, r.ParamsText())
	for i, s := range steps {
		lead := "              "
		if i == 0 {
			lead = "  Will do     "
		}
		fmt.Fprintf(&b, "%s%d. %s\n", lead, i+1, s.Description)
	}
	fmt.Fprintf(&b, "  Expected    %s\n  Confidence  %s\n", p.ExpectedEffect, p.Confidence)
	return b.String()
}

func (t *Triage) saveProposal(res *Result, steps []runbook.Planned) error {
	return writeJSON(filepath.Join(res.Dir, "proposal.json"), map[string]any{
		"proposal": res.Proposal, "policy": res.Policy, "runbook": res.Runbook, "params": res.Params, "steps": steps,
	})
}

func (t *Triage) remember(ctx context.Context, res *Result, err error) {
	if t.Record == nil {
		return
	}
	data := map[string]string{"outcome": res.Outcome, "policy": res.Policy, "runbook": res.Runbook, "params": res.Params,
		"healed": fmt.Sprint(res.Healed)}
	summary := "triage: " + res.Outcome
	if res.Proposal != nil {
		data["root_cause"], data["confidence"] = res.Proposal.RootCause, res.Proposal.Confidence
		summary = "triage: " + res.Proposal.RootCause + " -> " + res.Outcome
	}
	if res.Approval != nil {
		data["approval_method"], data["approver"] = res.Approval.Method, res.Approval.Approver
	}
	if err != nil {
		data["error"] = firstLine(err.Error())
	}
	tags := []string{"cloud:" + t.Spec.Target.Cloud, "runtime:" + t.Spec.Target.Runtime, "env:" + t.Spec.Environment}
	if res.Runbook != "" {
		tags = append(tags, "runbook:"+res.Runbook)
	}
	t.Record(ctx, memory.Event{Kind: memory.KindTriage, RunID: res.ID, Tags: tags, Summary: summary, Data: data})
}

// ---------------------------------------------------------------- AI

// investigate runs the read-only tool loop from the collected evidence.
func (t *Triage) investigate(ctx context.Context, evidence string) (*agent.Outcome, error) {
	if t.LLM == nil {
		return nil, errors.New("no AI provider")
	}
	tr := trace.From(ctx)
	l := &agent.Loop{LLM: t.LLM, System: prompts.Investigate, Tools: t.Tools(), MaxSteps: t.InvestigateSteps, Effort: "medium",
		Observe: func(s agent.Step) {
			var args []string
			for k, v := range s.Args {
				args = append(args, k+"="+v)
			}
			tr.AgentStepDone(s.N, t.InvestigateSteps, s.Action, args, s.Thought, len(s.Result), s.Duration, s.Error)
			switch {
			case s.Action == agent.Finish:
				t.say("    %2d. finish", s.N)
			case s.Error != "":
				t.say("    %2d. %s %s → error: %s", s.N, s.Action, strings.Join(args, " "), firstLine(s.Error))
			default:
				t.say("    %2d. %s %s", s.N, s.Action, strings.Join(args, " "))
			}
		}}
	return l.Run(ctx, evidence)
}

func (t *Triage) ask(ctx context.Context, evidence string, eligible []*runbook.Runbook) (*AIProposal, *llm.Response, error) {
	if t.LLM == nil {
		return nil, nil, errors.New("no AI provider")
	}
	ids := []string{}
	var cat strings.Builder
	for _, r := range eligible {
		ids = append(ids, r.ID)
		fmt.Fprintf(&cat, "\n### %s (risk: %s)\n%s\n%s\nParameters:\n", r.ID, r.Risk, r.Title, strings.TrimSpace(r.Description))
		for _, p := range r.Params {
			limits := p.Limits()
			if p.Type == runbook.TypeService {
				limits = "one of " + strings.Join(r.Services(AppOf(t.Spec)), ", ")
			}
			fmt.Fprintf(&cat, "- `%s` (%s, required=%v): %s\n", p.Name, limits, p.Required, p.Description)
		}
	}
	if len(eligible) == 0 {
		cat.WriteString("\nNo runbook is available for this deployment: answer `none`.\n")
	}
	prompt := evidence + "\n# Runbook catalogue (the only actions available)\n" + cat.String()
	resp, err := t.LLM.Complete(ctx, llm.Request{System: prompts.Triage, Prompt: prompt, Schema: Schema(ids), Effort: "medium"})
	if err != nil {
		return nil, resp, fmt.Errorf("AI triage: %w", err)
	}
	var p AIProposal
	if err := llm.Decode(resp, &p); err != nil {
		return nil, resp, err
	}
	// The schema restricts runbook_id, but a provider may not enforce schemas strictly: the
	// policy check that follows is the real gate. Normalise only the empty answer.
	if strings.TrimSpace(p.RunbookID) == "" {
		p.RunbookID = None
	}
	return &p, resp, nil
}

// Schema is the JSON schema of the AI's answer; runbook_id is an enum of the eligible ids + none.
func Schema(ids []string) json.RawMessage {
	enum, _ := json.Marshal(append(append([]string{}, ids...), None))
	return json.RawMessage(`{"type":"object","additionalProperties":false,
"required":["root_cause","evidence","runbook_id","params","expected_effect","confidence","reasoning"],
"properties":{"root_cause":{"type":"string"},
"evidence":{"type":"array","items":{"type":"string"}},
"runbook_id":{"type":"string","enum":` + string(enum) + `},
"params":{"type":"array","items":{"type":"object","additionalProperties":false,"required":["name","value"],
"properties":{"name":{"type":"string"},"value":{"type":"string"}}}},
"expected_effect":{"type":"string"},
"confidence":{"type":"string","enum":["high","medium","low"]},
"reasoning":{"type":"string"}}}`)
}

// ---------------------------------------------------------------- files

func (t *Triage) evidenceMD(res *Result, evidence, lastDeploy string) string {
	var b strings.Builder
	s := t.Spec
	fmt.Fprintf(&b, "# Triage evidence: %s (%s)\n\nTriage %s · target %s/%s · collected %s\n", t.App, s.Environment, res.ID, s.Target.Cloud, s.Target.Runtime, res.Started.Format(time.RFC3339))
	b.WriteString("\n## Services (deploy.yaml)\n\n| Service | Runtime | CPU | Memory | Replicas | Public | Health path |\n|---|---|---|---|---|---|---|\n")
	for _, sv := range s.Services {
		fmt.Fprintf(&b, "| %s | %s | %d | %d | %d | %v | %s |\n", sv.Name, s.EffectiveRuntime(sv), sv.CPU, sv.Memory, sv.Replicas, sv.Public, sv.HealthPath)
	}
	b.WriteString("\n## Checks\n\n| Result | Service / route | Running | URL | Detail |\n|---|---|---|---|---|\n")
	for _, c := range res.Before {
		mark := "OK"
		if c.Skipped {
			mark = "SKIP"
		} else if !c.OK {
			mark = "FAIL"
		}
		fmt.Fprintf(&b, "| %s | %s | %s | %s | %s |\n", mark, c.Service, c.Running, c.URL, strings.ReplaceAll(c.Detail, "|", "/"))
	}
	if lastDeploy != "" {
		fmt.Fprintf(&b, "\n## Last deploy\n\n%s\n", lastDeploy)
	}
	if evidence != "" {
		b.WriteString("\n# Evidence for the failing services\n" + evidence)
	}
	return b.String()
}

func writeJSON(path string, v any) error {
	b, err := json.MarshalIndent(v, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(path, append(b, '\n'), 0o600)
}

func tally(checks []health.Check) (healthy, total int, bad []string) {
	for _, c := range checks {
		if c.Skipped {
			continue
		}
		total++
		if c.OK {
			healthy++
		} else {
			bad = append(bad, c.Service)
		}
	}
	return healthy, total, bad
}

func orDefault(d, def time.Duration) time.Duration {
	if d > 0 {
		return d
	}
	return def
}
