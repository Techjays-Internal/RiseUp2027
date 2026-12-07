// Package llm is the single seam between infra-pilot and any language model.
// Every AI call is text-in / structured-JSON-out: the provider never gets tools, file access
// or shell access. The triage tool loop (internal/agent) is built on top of this: the model
// names a tool in its JSON answer and infra-pilot decides whether and how to run it.
package llm

import (
	"context"
	"encoding/json"
	"fmt"
	"time"

	"infra-pilot/internal/config"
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

// New returns the adapter selected in configuration, wrapped with bounded retries of transient
// failures (llm.retries; see retry.go). Every provider gets the same retry layer.
func New(c config.LLM) (Provider, error) {
	var p Provider
	switch c.Provider {
	case "claude-code":
		p = &ClaudeCode{Model: c.Model, Effort: c.Effort, Timeout: c.Timeout}
	case "anthropic":
		a, err := NewAnthropic(c)
		if err != nil {
			return nil, err
		}
		p = a
	case "openai-compatible":
		p = &OpenAICompatible{BaseURL: c.BaseURL, Model: c.Model, APIKeyEnv: c.APIKeyEnv, Effort: c.Effort, Timeout: c.Timeout}
	default:
		return nil, fmt.Errorf("unknown llm provider %q", c.Provider)
	}
	return WithRetry(p, 1+c.RetryCount()), nil
}

// Decode unmarshals a response into v.
func Decode(r *Response, v any) error {
	if err := json.Unmarshal(r.JSON, v); err != nil {
		return fmt.Errorf("model returned invalid JSON for the expected shape: %w: %w", ErrBadOutput, err)
	}
	return nil
}
