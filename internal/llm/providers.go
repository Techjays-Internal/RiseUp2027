package llm

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"strings"
	"syscall"
	"time"

	"github.com/anthropics/anthropic-sdk-go/v2"
	"github.com/anthropics/anthropic-sdk-go/v2/option"

	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
)

// Anthropic calls the Claude API through the official Go SDK, using structured
// outputs (output_config.format) and adaptive thinking with a configurable effort.
// Server-side refusal fallbacks are enabled ("default" routing).
type Anthropic struct {
	client  anthropic.Client
	model   string
	effort  string
	timeout time.Duration
}

func NewAnthropic(c config.LLM) (*Anthropic, error) {
	keyEnv := c.APIKeyEnv
	if keyEnv == "" {
		keyEnv = "ANTHROPIC_API_KEY"
	}
	// One retry layer for every provider (retry.go): the SDK's own retries are switched off.
	opts := []option.RequestOption{option.WithMaxRetries(0)}
	if k := os.Getenv(keyEnv); k != "" {
		opts = append(opts, option.WithAPIKey(k))
	} // otherwise the SDK resolves credentials itself (e.g. `ant auth login` profile)
	model := c.Model
	if model == "" {
		model = DefaultClaudeModel
	}
	return &Anthropic{client: anthropic.NewClient(opts...), model: model, effort: c.Effort, timeout: c.Timeout}, nil
}

func (a *Anthropic) Name() string { return "anthropic" }

func (a *Anthropic) Complete(ctx context.Context, r Request) (*Response, error) {
	if a.timeout > 0 {
		var cancel context.CancelFunc
		ctx, cancel = context.WithTimeout(ctx, a.timeout)
		defer cancel()
	}
	var schema map[string]any
	if err := json.Unmarshal(r.Schema, &schema); err != nil {
		return nil, fmt.Errorf("anthropic: invalid schema: %w: %w", ErrBadOutput, err)
	}
	maxTokens := int64(r.MaxTokens)
	if maxTokens == 0 {
		maxTokens = 32000
	}
	start := time.Now()
	stream := a.client.Beta.Messages.NewStreaming(ctx, anthropic.BetaMessageNewParams{
		Model:     anthropic.Model(a.model),
		MaxTokens: maxTokens,
		System:    []anthropic.BetaTextBlockParam{{Text: r.System}},
		Messages: []anthropic.BetaMessageParam{
			anthropic.NewBetaUserMessage(anthropic.NewBetaTextBlock(r.Prompt)),
		},
		OutputConfig: anthropic.BetaOutputConfigParam{
			Effort: anthropic.BetaOutputConfigEffort(effortOr(r.Effort, a.effort)),
			Format: anthropic.BetaJSONOutputFormatParam{Schema: schema},
		},
		Fallbacks: anthropic.BetaFallbacksParamOfDefault(),
		Betas:     []anthropic.AnthropicBeta{"server-side-fallback-2026-07-01"},
	})
	msg := anthropic.BetaMessage{}
	for stream.Next() {
		if err := msg.Accumulate(stream.Current()); err != nil {
			return nil, fmt.Errorf("anthropic: %w", err)
		}
	}
	if err := stream.Err(); err != nil {
		var apierr *anthropic.Error
		if errors.As(err, &apierr) {
			return nil, fmt.Errorf("anthropic: %w: %w", &HTTPError{Provider: "anthropic", Status: apierr.StatusCode, Body: truncate(err.Error(), 400)}, err)
		}
		return nil, fmt.Errorf("anthropic: %w", err)
	}
	switch msg.StopReason {
	case anthropic.BetaStopReasonRefusal:
		return nil, fmt.Errorf("anthropic: request refused by the model: %w", ErrBadOutput)
	case anthropic.BetaStopReasonMaxTokens:
		return nil, fmt.Errorf("anthropic: response truncated at max_tokens=%d: %w", maxTokens, ErrBadOutput)
	}
	var text string
	for _, b := range msg.Content {
		if t, ok := b.AsAny().(anthropic.BetaTextBlock); ok {
			text += t.Text
		}
	}
	if !json.Valid([]byte(text)) {
		return nil, fmt.Errorf("anthropic: response is not valid JSON: %w", ErrBadOutput)
	}
	return &Response{
		JSON:         json.RawMessage(text),
		Provider:     a.Name(),
		Model:        string(msg.Model),
		InputTokens:  int(msg.Usage.InputTokens + msg.Usage.CacheCreationInputTokens + msg.Usage.CacheReadInputTokens),
		OutputTokens: int(msg.Usage.OutputTokens),
		Duration:     time.Since(start),
	}, nil
}

func effortOr(override, def string) string {
	if override != "" {
		return override
	}
	return def
}

// ClaudeCode calls the Claude Code CLI in headless mode on the user's existing
// subscription. It runs with NO tools (--tools ""), no MCP servers, no session
// persistence, a replacement system prompt, and from an empty temporary working
// directory so no project files or settings are loaded.
//
// It is non-interactive: -p (print mode) reads the prompt from stdin (a pipe, never a TTY) and
// writes one JSON result to stdout. Each call runs its own process in its own temporary directory
// with a hard per-call timeout (execx kills the whole process group), and the struct is read-only
// after construction, so concurrent calls are safe.
type ClaudeCode struct {
	Model   string
	Effort  string
	Timeout time.Duration
	Binary  string // default "claude"
}

func (c *ClaudeCode) Name() string { return "claude-code" }

type claudeResult struct {
	IsError          bool            `json:"is_error"`
	Subtype          string          `json:"subtype"`
	Result           string          `json:"result"`
	StructuredOutput json.RawMessage `json:"structured_output"`
	TotalCostUSD     float64         `json:"total_cost_usd"`
	Usage            struct {
		InputTokens         int `json:"input_tokens"`
		OutputTokens        int `json:"output_tokens"`
		CacheCreationTokens int `json:"cache_creation_input_tokens"`
		CacheReadTokens     int `json:"cache_read_input_tokens"`
	} `json:"usage"`
}

func (c *ClaudeCode) Complete(ctx context.Context, r Request) (*Response, error) {
	bin := c.Binary
	if bin == "" {
		bin = "claude"
	}
	model := c.Model
	if model == "" {
		model = DefaultClaudeModel
	}
	dir, err := os.MkdirTemp("", "infra-pilot-llm-")
	if err != nil {
		return nil, err
	}
	defer os.RemoveAll(dir)

	args := []string{"-p",
		"--output-format", "json",
		"--tools", "",
		"--strict-mcp-config",
		"--no-session-persistence",
		"--model", model,
		"--system-prompt", r.System,
		"--json-schema", string(r.Schema),
	}
	effort := c.Effort
	if r.Effort != "" {
		effort = r.Effort
	}
	if effort != "" {
		args = append(args, "--effort", effort)
	}
	res, err := execx.Run(ctx, execx.Cmd{Name: bin, Args: args, Dir: dir, Stdin: strings.NewReader(r.Prompt), Timeout: c.Timeout})
	var out claudeResult
	if err != nil {
		// A failed run still prints its JSON result (e.g. "API Error: 529 overloaded"): report that,
		// keeping err wrapped so timeouts stay recognisable to the retry layer.
		if json.Unmarshal([]byte(res.Stdout), &out) == nil && out.IsError && out.Result != "" {
			return nil, fmt.Errorf("claude-code: %s: %s: %w", out.Subtype, execx.Tail(out.Result, 5), err)
		}
		return nil, fmt.Errorf("claude-code: %w", err)
	}
	if err := json.Unmarshal([]byte(res.Stdout), &out); err != nil {
		return nil, fmt.Errorf("claude-code: unexpected output: %w: %v: %s", ErrBadOutput, err, execx.Tail(res.Stdout, 5))
	}
	if out.IsError || out.Subtype != "success" {
		return nil, fmt.Errorf("claude-code: %s: %s", out.Subtype, execx.Tail(out.Result, 5))
	}
	if len(out.StructuredOutput) == 0 || string(out.StructuredOutput) == "null" {
		return nil, fmt.Errorf("claude-code: no structured output returned: %w", ErrBadOutput)
	}
	return &Response{
		JSON:         out.StructuredOutput,
		Provider:     c.Name(),
		Model:        model,
		InputTokens:  out.Usage.InputTokens + out.Usage.CacheCreationTokens + out.Usage.CacheReadTokens,
		OutputTokens: out.Usage.OutputTokens,
		CostUSD:      out.TotalCostUSD, // notional on a subscription; recorded for comparison
		Duration:     res.Duration,
	}, nil
}

// OpenAICompatible calls any endpoint implementing the OpenAI Chat Completions API
// with JSON-schema response formats: e.g. Google Gemini's OpenAI-compatible endpoint,
// Ollama or vLLM (self-hosted models in Week 2).
type OpenAICompatible struct {
	BaseURL   string
	Model     string
	APIKeyEnv string
	Effort    string // optional default reasoning_effort (low | medium | high | xhigh | max)
	Timeout   time.Duration
	Client    *http.Client
}

func (o *OpenAICompatible) Name() string { return "openai-compatible" }

func (o *OpenAICompatible) Complete(ctx context.Context, r Request) (*Response, error) {
	var schema any
	if err := json.Unmarshal(r.Schema, &schema); err != nil {
		return nil, fmt.Errorf("openai-compatible: invalid schema: %w: %w", ErrBadOutput, err)
	}
	payload := map[string]any{
		"model": o.Model,
		"messages": []map[string]string{
			{"role": "system", "content": r.System},
			{"role": "user", "content": r.Prompt},
		},
		"response_format": map[string]any{
			"type":        "json_schema",
			"json_schema": map[string]any{"name": "result", "schema": schema, "strict": true},
		},
	}
	// Thinking effort: the per-call override wins over the configured default.
	// Sent as the standard reasoning_effort field (SubAPI maps it to Claude's --effort).
	effort := o.Effort
	if r.Effort != "" {
		effort = r.Effort
	}
	if effort != "" {
		payload["reasoning_effort"] = effort
	}
	body, _ := json.Marshal(payload)
	if o.Timeout > 0 {
		var cancel context.CancelFunc
		ctx, cancel = context.WithTimeout(ctx, o.Timeout)
		defer cancel()
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, strings.TrimRight(o.BaseURL, "/")+"/chat/completions", bytes.NewReader(body))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	if o.APIKeyEnv != "" {
		key := os.Getenv(o.APIKeyEnv)
		if key == "" {
			return nil, fmt.Errorf("openai-compatible: environment variable %s is not set", o.APIKeyEnv)
		}
		if !secureEndpoint(req.URL) {
			return nil, fmt.Errorf("openai-compatible: refusing to send the API key in %s over plain HTTP to %s; use https (plain http is allowed only for localhost)", o.APIKeyEnv, req.URL.Host)
		}
		req.Header.Set("Authorization", "Bearer "+key)
	}
	client := o.Client
	if client == nil {
		client = http.DefaultClient
	}
	start := time.Now()
	resp, err := client.Do(req)
	if err != nil {
		if errors.Is(err, syscall.ECONNREFUSED) {
			return nil, fmt.Errorf("openai-compatible: nothing is listening at %s (is the SubAPI gateway running? check with: subapi status): %w", o.BaseURL, err)
		}
		return nil, fmt.Errorf("openai-compatible: %w", err)
	}
	defer resp.Body.Close()
	raw, _ := io.ReadAll(io.LimitReader(resp.Body, 32<<20))
	if resp.StatusCode/100 != 2 {
		return nil, &HTTPError{Provider: o.Name(), Status: resp.StatusCode, Body: truncate(string(raw), 400)}
	}
	var out struct {
		Model   string `json:"model"`
		Choices []struct {
			FinishReason string `json:"finish_reason"`
			Message      struct {
				Content string `json:"content"`
			} `json:"message"`
		} `json:"choices"`
		Usage struct {
			PromptTokens     int `json:"prompt_tokens"`
			CompletionTokens int `json:"completion_tokens"`
		} `json:"usage"`
	}
	if err := json.Unmarshal(raw, &out); err != nil {
		return nil, fmt.Errorf("openai-compatible: unexpected response: %w: %w", ErrBadOutput, err)
	}
	if len(out.Choices) == 0 {
		return nil, fmt.Errorf("openai-compatible: no choices returned")
	}
	if out.Choices[0].FinishReason == "length" {
		return nil, fmt.Errorf("openai-compatible: response truncated: %w", ErrBadOutput)
	}
	content := strings.TrimSpace(out.Choices[0].Message.Content)
	if !json.Valid([]byte(content)) {
		return nil, fmt.Errorf("openai-compatible: response is not valid JSON: %w", ErrBadOutput)
	}
	return &Response{JSON: json.RawMessage(content), Provider: o.Name(), Model: out.Model,
		InputTokens: out.Usage.PromptTokens, OutputTokens: out.Usage.CompletionTokens, Duration: time.Since(start)}, nil
}

func truncate(s string, n int) string {
	if len(s) <= n {
		return s
	}
	return s[:n] + "..."
}

// secureEndpoint reports whether credentials may be sent to u: https anywhere, plain http only to
// the local machine (the SubAPI gateway on 127.0.0.1, a local Ollama).
func secureEndpoint(u *url.URL) bool {
	if u.Scheme == "https" {
		return true
	}
	h := u.Hostname()
	if h == "localhost" {
		return true
	}
	ip := net.ParseIP(h)
	return u.Scheme == "http" && ip != nil && ip.IsLoopback()
}
