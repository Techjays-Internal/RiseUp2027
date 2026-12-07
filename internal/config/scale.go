package config

import (
	"fmt"
	"os"
	"strings"
)

// Scalability settings of the agent itself: Terraform parallelism, model-call retries, AWS CLI
// throttling retries and run-history retention. Every default keeps earlier behaviour except
// where noted (model-call retries and AWS CLI retries are new, bounded and transient-only).

// DefaultParallelism is Terraform's -parallelism when iac.parallelism is not set (earlier fixed value).
const DefaultParallelism = 30

// MaxParallelism bounds iac.parallelism: the AWS provider was seen to stop responding at 30.
const MaxParallelism = 256

// DefaultLLMRetries is the number of retries after a transient model-call failure: 3 attempts in
// all, waiting about 10s and then 30s (internal/llm/retry.go).
const DefaultLLMRetries = 2

// Runs bounds the run history of each deployment.
type Runs struct {
	// Keep is how many finished runs to keep per deployment (.infra-pilot/runs/<app>/<id>/). Older
	// finished runs are deleted after each new run. 0 (default) keeps every run, as before. Runs
	// that await approval, the latest run and the newest run of each kind are never deleted.
	Keep int `yaml:"keep"`
}

// LLMRetries returns the effective retry count for model calls.
func (c *Config) LLMRetries() int { return c.LLM.RetryCount() }

// RetryCount returns the effective retry count for model calls (default DefaultLLMRetries).
func (l LLM) RetryCount() int {
	if l.Retries == nil {
		return DefaultLLMRetries
	}
	return max(*l.Retries, 0)
}

// TerraformParallelism returns the effective -parallelism (default 30).
func (c *Config) TerraformParallelism() int {
	if c.IaC.Parallelism <= 0 {
		return DefaultParallelism
	}
	return c.IaC.Parallelism
}

func (c *Config) validateScale() error {
	if c.IaC.Parallelism < 0 || c.IaC.Parallelism > MaxParallelism {
		return fmt.Errorf("iac.parallelism %d: use 1-%d (default %d)", c.IaC.Parallelism, MaxParallelism, DefaultParallelism)
	}
	if c.Runs.Keep < 0 {
		return fmt.Errorf("runs.keep must not be negative (0 keeps every run)")
	}
	if c.LLM.Retries != nil && (*c.LLM.Retries < 0 || *c.LLM.Retries > 10) {
		return fmt.Errorf("llm.retries %d: use 0-10 (default %d)", *c.LLM.Retries, DefaultLLMRetries)
	}
	return nil
}

// AWS CLI retry settings for throttled or transiently failing API calls. The AWS CLI reads them
// from the environment; they are added only to `aws` commands (the Terraform AWS provider keeps
// its own, larger retry budget) and only when the caller has not set them.
const (
	AWSRetryModeEnv   = "AWS_RETRY_MODE"
	AWSMaxAttemptsEnv = "AWS_MAX_ATTEMPTS"
	awsCLIRetryMode   = "adaptive" // standard retries plus client-side rate limiting on throttling
	awsCLIMaxAttempts = "8"
)

// AWSCLIRetryEnv returns env with the AWS CLI retry settings added unless env or the process
// environment already sets them.
func AWSCLIRetryEnv(env []string) []string {
	out := append([]string(nil), env...)
	for _, kv := range [][2]string{{AWSRetryModeEnv, awsCLIRetryMode}, {AWSMaxAttemptsEnv, awsCLIMaxAttempts}} {
		if hasEnv(env, kv[0]) || os.Getenv(kv[0]) != "" {
			continue
		}
		out = append(out, kv[0]+"="+kv[1])
	}
	return out
}

func hasEnv(env []string, key string) bool {
	for _, e := range env {
		if strings.HasPrefix(e, key+"=") {
			return true
		}
	}
	return false
}
