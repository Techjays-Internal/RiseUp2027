package memory

import (
	"context"
	_ "embed"
	"encoding/json"
	"fmt"
	"sort"
	"strings"

	"gopkg.in/yaml.v3"

	"infra-pilot/internal/llm"
)

//go:embed distill.md
var distillPrompt string

// MaxDistilled bounds the lessons produced per run.
const MaxDistilled = 3

var distillSchema = json.RawMessage(`{"type":"object","additionalProperties":false,"required":["lessons"],
"properties":{"lessons":{"type":"array","items":{"type":"object","additionalProperties":false,
"required":["reinforces","stage","tags","guidance"],
"properties":{"reinforces":{"type":"string"},"stage":{"type":"string","enum":["spec","generate","remediate","any"]},
"tags":{"type":"array","items":{"type":"string"}},"guidance":{"type":"string"}}}}}}`)

type distilled struct {
	Lessons []struct {
		Reinforces string   `json:"reinforces"`
		Stage      string   `json:"stage"`
		Tags       []string `json:"tags"`
		Guidance   string   `json:"guidance"`
	} `json:"lessons"`
}

// DistillResult reports what a distillation did.
type DistillResult struct {
	New        []string `json:"new,omitempty"`
	Reinforced []string `json:"reinforced,omitempty"`
	Promoted   []string `json:"promoted,omitempty"`
	Rejected   int      `json:"rejected,omitempty"`
}

// Distill turns a run's events into at most MaxDistilled candidate lessons with ONE AI call.
// success says whether the run ended well; only successful runs count as reinforcement.
// It makes no call when there are no events.
func Distill(ctx context.Context, p llm.Provider, st Store, runID string, runTags []string, events []Event, success bool, promoteAfter int) (*DistillResult, *llm.Response, error) {
	res := &DistillResult{}
	if len(events) == 0 || p == nil || st == nil {
		return res, nil, nil
	}
	runTags = NormTags(runTags)
	existing, _ := st.Lessons(ctx, Query{Tags: runTags, Status: []string{StatusCandidate, StatusActive}})
	if len(existing) > 20 {
		existing = existing[:20]
	}
	var b strings.Builder
	fmt.Fprintf(&b, "Run outcome: %s\nRun tags: %s\n\n## Events\n", map[bool]string{true: "successful", false: "not successful"}[success], strings.Join(runTags, ", "))
	for _, e := range events {
		fmt.Fprintf(&b, "- [%s] %s", e.Kind, e.Summary)
		for k, v := range e.Data {
			fmt.Fprintf(&b, " | %s: %s", k, v)
		}
		b.WriteString("\n")
	}
	b.WriteString("\n## Existing lessons\n")
	if len(existing) == 0 {
		b.WriteString("(none)\n")
	}
	for _, l := range existing {
		fmt.Fprintf(&b, "- id=%s status=%s tags=%s: %s\n", l.ID, l.Status, strings.Join(l.Tags, ","), l.Guidance)
	}
	prompt := Redact(b.String(), 12000)
	resp, err := p.Complete(ctx, llm.Request{System: distillPrompt, Prompt: prompt, Schema: distillSchema, MaxTokens: 4000})
	if err != nil {
		return res, nil, err
	}
	var out distilled
	if err := llm.Decode(resp, &out); err != nil {
		return res, resp, err
	}
	known := map[string]bool{}
	for _, l := range existing {
		known[l.ID] = true
	}
	allowed := map[string]bool{}
	for _, t := range runTags {
		allowed[t] = true
	}
	for _, e := range events {
		for _, t := range e.Tags {
			allowed[t] = true
		}
	}
	var reinforce []string
	for i, d := range out.Lessons {
		if i >= MaxDistilled {
			break
		}
		g := Redact(strings.TrimSpace(d.Guidance), 400)
		if !SafeGuidance(g) {
			res.Rejected++
			continue
		}
		if d.Reinforces != "" && known[d.Reinforces] {
			if success {
				reinforce = append(reinforce, d.Reinforces)
			}
			res.Reinforced = append(res.Reinforced, d.Reinforces)
			continue
		}
		var tags []string
		for _, t := range NormTags(d.Tags) {
			if allowed[t] { // only tags that describe this run; prevents over-general lessons
				tags = append(tags, t)
			}
		}
		if len(tags) == 0 {
			res.Rejected++
			continue
		}
		l := Lesson{Tags: tags, Stage: d.Stage, Guidance: g, Evidence: []string{runID}, Status: StatusCandidate, Source: SourceAuto}
		if success {
			l.SuccessCount = 1
		}
		l.ID = LessonID(l.Guidance, l.Tags)
		if err := st.Upsert(ctx, l); err != nil {
			return res, resp, err
		}
		res.New = append(res.New, l.ID)
	}
	promoted, err := Reinforce(ctx, st, reinforce, runID, promoteAfter)
	res.Promoted = promoted
	return res, resp, err
}

// Correction is one change an engineer made to the AI-drafted deploy.yaml.
type Correction struct {
	Path   string `json:"path"` // e.g. services[frontend].memory
	Before string `json:"before"`
	After  string `json:"after"`
}

// maxCorrections bounds how many corrections one diff records.
const maxCorrections = 50

// DiffSpecs compares the AI draft with the current (human-edited) deploy.yaml. Lists of
// objects are matched by their "name" field; the free-text "notes" are ignored. Values whose
// path or variable name looks secret are redacted.
func DiffSpecs(aiYAML, currentYAML []byte) ([]Correction, error) {
	var a, b any
	if err := yaml.Unmarshal(aiYAML, &a); err != nil {
		return nil, fmt.Errorf("ai draft: %w", err)
	}
	if err := yaml.Unmarshal(currentYAML, &b); err != nil {
		return nil, fmt.Errorf("current spec: %w", err)
	}
	var out []Correction
	diff("", a, b, &out)
	sort.Slice(out, func(i, j int) bool { return out[i].Path < out[j].Path })
	if len(out) > maxCorrections {
		out = out[:maxCorrections]
	}
	return out, nil
}

func diff(path string, a, b any, out *[]Correction) {
	if path == "notes" || strings.HasSuffix(path, ".notes") {
		return
	}
	am, aok := a.(map[string]any)
	bm, bok := b.(map[string]any)
	if aok && bok {
		keys := map[string]bool{}
		for k := range am {
			keys[k] = true
		}
		for k := range bm {
			keys[k] = true
		}
		for k := range keys {
			diff(join(path, k), am[k], bm[k], out)
		}
		return
	}
	al, aok := a.([]any)
	bl, bok := b.([]any)
	if aok && bok && named(al) && named(bl) {
		ai, bi := byName(al), byName(bl)
		names := map[string]bool{}
		for n := range ai {
			names[n] = true
		}
		for n := range bi {
			names[n] = true
		}
		for n := range names {
			diff(fmt.Sprintf("%s[%s]", path, n), ai[n], bi[n], out)
		}
		return
	}
	as, bs := render(a), render(b)
	if as == bs {
		return
	}
	*out = append(*out, Correction{Path: path, Before: redactValue(path, a, as), After: redactValue(path, b, bs)})
}

func join(p, k string) string {
	if p == "" {
		return k
	}
	return p + "." + k
}

func named(l []any) bool {
	if len(l) == 0 {
		return false
	}
	for _, x := range l {
		m, ok := x.(map[string]any)
		if !ok {
			return false
		}
		if _, ok := m["name"].(string); !ok {
			return false
		}
	}
	return true
}

func byName(l []any) map[string]any {
	m := map[string]any{}
	for _, x := range l {
		mm := x.(map[string]any)
		m[mm["name"].(string)] = mm
	}
	return m
}

func render(v any) string {
	if v == nil {
		return "(absent)"
	}
	switch x := v.(type) {
	case string:
		return x
	case map[string]any, []any:
		b, _ := yaml.Marshal(x)
		return strings.TrimSpace(string(b))
	}
	return fmt.Sprint(v)
}

// redactValue hides values of env entries whose name looks secret, then applies Redact.
func redactValue(path string, raw any, s string) string {
	if secretName.MatchString(path) && !strings.Contains(path, "secret_env") {
		return "[REDACTED]"
	}
	if m, ok := raw.(map[string]any); ok {
		if n, _ := m["name"].(string); secretName.MatchString(n) && !strings.Contains(path, "secret_env") {
			return "[REDACTED]"
		}
	}
	return Redact(s, 300)
}
