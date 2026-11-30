// Package llm is the single seam between infra-pilot and any language model.
// Every AI call is text-in / structured-JSON-out: the provider never gets tools, file access
// or shell access. The triage tool loop (internal/agent) is built on top of this: the model
// names a tool in its JSON answer and infra-pilot decides whether and how to run it.
package llm

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"time"

	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
)

// Request is one structured-output call.
type Request struct {
	System    string          // instructions
	Prompt    string          // task input
	Schema    json.RawMessage // JSON Schema the response must satisfy
	MaxTokens int
	Effort    string // optional per-call override of the configured effort (e.g. "medium" for summaries)
}

// Response carries the validated JSON object and usage data for the run record.
type Response struct {
	JSON         json.RawMessage `json:"-"`
	Provider     string          `json:"provider"`
	Model        string          `json:"model"`
	InputTokens  int             `json:"input_tokens"`
	OutputTokens int             `json:"output_tokens"`
	CostUSD      float64         `json:"cost_usd,omitempty"`
	Duration     time.Duration   `json:"duration_ns"`
}

// Provider is implemented by each adapter.
type Provider interface {
	Name() string
	Complete(ctx context.Context, r Request) (*Response, error)
}

// DefaultClaudeModel is used by the claude-code and anthropic adapters when no model is configured.
const DefaultClaudeModel = "claude-opus-5-5"

// New returns the adapter selected in configuration.
func New(c config.LLM) (Provider, error) {
	switch c.Provider {
	case "claude-code":
		return &retryOnTimeout{&ClaudeCode{Model: c.Model, Effort: c.Effort, Timeout: c.Timeout}}, nil
	case "anthropic":
		return NewAnthropic(c)
	case "openai-compatible":
		return &OpenAICompatible{BaseURL: c.BaseURL, Model: c.Model, APIKeyEnv: c.APIKeyEnv, Effort: c.Effort, Timeout: c.Timeout}, nil
	}
	return nil, fmt.Errorf("unknown llm provider %q", c.Provider)
}

// Decode unmarshals a response into v.
func Decode(r *Response, v any) error {
	if err := json.Unmarshal(r.JSON, v); err != nil {
		return fmt.Errorf("model returned invalid JSON for the expected shape: %w", err)
	}
	return nil
}

// retryOnTimeout retries a call once when it timed out (a slow or stalled CLI run),
// so one stuck call cannot hold a deployment for long.
type retryOnTimeout struct{ Provider }

func (r *retryOnTimeout) Complete(ctx context.Context, req Request) (*Response, error) {
	resp, err := r.Provider.Complete(ctx, req)
	if err != nil && errors.Is(err, execx.ErrTimeout) && ctx.Err() == nil {
		return r.Provider.Complete(ctx, req)
	}
	return resp, err
}
