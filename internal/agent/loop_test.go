package agent

import (
	"context"
	"encoding/json"
	"errors"
	"strings"
	"testing"

	"infra-pilot/internal/llm"
)

// scripted returns one canned JSON answer per call and records the prompts it was given.
type scripted struct {
	answers []string
	prompts []string
	systems []string
}

func (s *scripted) Name() string { return "scripted" }
func (s *scripted) Complete(_ context.Context, r llm.Request) (*llm.Response, error) {
	s.prompts = append(s.prompts, r.Prompt)
	s.systems = append(s.systems, r.System)
	if len(s.answers) == 0 {
		return nil, errors.New("no more answers")
	}
	a := s.answers[0]
	s.answers = s.answers[1:]
	return &llm.Response{JSON: json.RawMessage(a), InputTokens: 10, OutputTokens: 2}, nil
}

type echo struct{ calls int }

func (e *echo) Name() string        { return "logs" }
func (e *echo) Description() string { return "Recent logs of one service." }
func (e *echo) Params() []Param {
	return []Param{{Name: "service", Description: "service name", Required: true, Enum: []string{"web", "worker"}}}
}
func (e *echo) Run(_ context.Context, a map[string]string) (string, error) {
	e.calls++
	if a["service"] == "worker" {
		return "", errors.New("log group not found. Hint: the worker logs to /ecs/app/worker")
	}
	return "OOMKilled: container exceeded 512 MiB", nil
}

func TestLoopCallsToolsThenFinishes(t *testing.T) {
	m := &scripted{answers: []string{
		`{"thought":"check the logs","action":"logs","args":[{"name":"service","value":"web"}],"findings":""}`,
		`{"thought":"enough","action":"finish","args":[],"findings":"web is OOM killed at 512 MiB"}`,
	}}
	tool := &echo{}
	var observed []Step
	o, err := (&Loop{LLM: m, System: "Investigate.", Tools: []Tool{tool}, Observe: func(s Step) { observed = append(observed, s) }}).Run(context.Background(), "web is down")
	if err != nil {
		t.Fatal(err)
	}
	if o.StoppedBy != Finish || !strings.Contains(o.Findings, "OOM") || tool.calls != 1 || o.ModelCalls != 2 {
		t.Fatalf("outcome %+v", o)
	}
	if len(observed) != 2 || o.InputTokens != 20 {
		t.Fatalf("observer saw %d steps, tokens %d", len(observed), o.InputTokens)
	}
	if !strings.Contains(m.prompts[1], "OOMKilled") {
		t.Fatal("the tool result must be in the next prompt")
	}
	if !strings.Contains(m.systems[0], "### logs") || !strings.Contains(m.systems[0], "One of: web, worker") {
		t.Fatal("the catalogue must describe the tool and its arguments")
	}
}

func TestLoopFeedsBackErrorsWithHints(t *testing.T) {
	m := &scripted{answers: []string{
		`{"thought":"x","action":"shell","args":[],"findings":""}`,
		`{"thought":"x","action":"logs","args":[],"findings":""}`,
		`{"thought":"x","action":"logs","args":[{"name":"service","value":"db"}],"findings":""}`,
		`{"thought":"x","action":"logs","args":[{"name":"service","value":"worker"}],"findings":""}`,
		`{"thought":"x","action":"logs","args":[{"name":"service","value":"web"},{"name":"since","value":"1h"}],"findings":""}`,
		`{"thought":"done","action":"finish","args":[],"findings":"f"}`,
	}}
	tool := &echo{}
	o, err := (&Loop{LLM: m, Tools: []Tool{tool}}).Run(context.Background(), "task")
	if err != nil {
		t.Fatal(err)
	}
	wants := []string{"unknown tool", "missing required argument", "must be one of", "Hint: the worker logs", "has no argument"}
	for i, w := range wants {
		if !strings.Contains(o.Steps[i].Error, w) {
			t.Errorf("step %d: want %q in %q", i+1, w, o.Steps[i].Error)
		}
	}
	if o.ToolErrors != 5 || tool.calls != 1 {
		t.Fatalf("tool errors %d, tool calls %d (only valid calls reach the tool)", o.ToolErrors, tool.calls)
	}
	if !strings.Contains(m.prompts[1], "ERROR: unknown tool") {
		t.Fatal("errors must be fed back to the model")
	}
}

func TestLoopStopsAtStepLimit(t *testing.T) {
	ans := `{"thought":"again","action":"logs","args":[{"name":"service","value":"web"}],"findings":""}`
	m := &scripted{answers: []string{ans, ans, ans}}
	o, err := (&Loop{LLM: m, Tools: []Tool{&echo{}}, MaxSteps: 3}).Run(context.Background(), "task")
	if err != nil {
		t.Fatal(err)
	}
	if o.StoppedBy != "step_limit" || len(o.Steps) != 3 || o.ModelCalls != 3 {
		t.Fatalf("outcome %+v", o)
	}
	if !strings.Contains(o.Steps[1].Result, "already made this exact call") {
		t.Fatal("a repeated call should be pointed out")
	}
	if !strings.Contains(m.prompts[2], "last step") {
		t.Fatal("the last step must ask the model to finish")
	}
}

func TestLoopGivesUpOnRepeatedInvalidAnswers(t *testing.T) {
	m := &scripted{answers: []string{`not json`, `still not`}}
	_, err := (&Loop{LLM: m, Tools: []Tool{&echo{}}}).Run(context.Background(), "task")
	if err == nil {
		t.Fatal("two invalid answers in a row must fail the loop")
	}
}

func TestSchemaEnumeratesTools(t *testing.T) {
	var s map[string]any
	if err := json.Unmarshal(Schema([]string{"logs"}), &s); err != nil {
		t.Fatal(err)
	}
	enum := s["properties"].(map[string]any)["action"].(map[string]any)["enum"].([]any)
	if len(enum) != 2 || enum[1] != Finish {
		t.Fatalf("enum %v", enum)
	}
}
