package config

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func loadYAML(t *testing.T, y string) (*Config, error) {
	t.Helper()
	p := filepath.Join(t.TempDir(), FileName)
	if err := os.WriteFile(p, []byte(y), 0o644); err != nil {
		t.Fatal(err)
	}
	return Load(p)
}

func TestScaleDefaultsKeepEarlierBehaviour(t *testing.T) {
	c, err := loadYAML(t, "llm: {provider: claude-code}\n")
	if err != nil {
		t.Fatal(err)
	}
	if c.TerraformParallelism() != 30 || c.IaC.Parallelism != 30 {
		t.Errorf("default parallelism must stay 30, got %d", c.TerraformParallelism())
	}
	if c.Runs.Keep != 0 {
		t.Errorf("run history is kept in full by default, got keep=%d", c.Runs.Keep)
	}
	if c.LLM.RetryCount() != DefaultLLMRetries {
		t.Errorf("default retries = %d", c.LLM.RetryCount())
	}
}

func TestScaleSettingsFromYAML(t *testing.T) {
	c, err := loadYAML(t, "iac: {parallelism: 12}\nruns: {keep: 25}\nllm: {retries: 0}\n")
	if err != nil {
		t.Fatal(err)
	}
	if c.TerraformParallelism() != 12 || c.Runs.Keep != 25 || c.LLM.RetryCount() != 0 {
		t.Errorf("settings not loaded: parallelism %d keep %d retries %d", c.TerraformParallelism(), c.Runs.Keep, c.LLM.RetryCount())
	}
	for _, bad := range []string{"iac: {parallelism: -1}\n", "iac: {parallelism: 1000}\n", "runs: {keep: -2}\n", "llm: {retries: 50}\n"} {
		if _, err := loadYAML(t, bad); err == nil {
			t.Errorf("%q must be rejected", strings.TrimSpace(bad))
		}
	}
}

func TestStagingProfileAutoscales(t *testing.T) {
	st, _ := (&Config{}).Profile("staging")
	if st.AutoscalingMin < 2 || st.AutoscalingMax < 4 || !st.DBStorageAutoscaling {
		t.Fatalf("staging must autoscale: %+v", st)
	}
	req := strings.Join(st.Requirements(), "\n")
	for _, want := range []string{"autoscaling_max_count >= 4", "autoscaling_min_count >= 2", "max_allocated_storage"} {
		if !strings.Contains(req, want) {
			t.Errorf("requirements miss %q:\n%s", want, req)
		}
	}
	for _, name := range []string{FileName, "infra-pilot.aws.yaml"} {
		c, err := Load(projectFile(t, name))
		if err != nil {
			t.Fatal(err)
		}
		if p, _ := c.Profile("staging"); p.AutoscalingMin < 2 || p.AutoscalingMax < 4 || !p.DBStorageAutoscaling {
			t.Errorf("%s: staging profile must autoscale: %+v", name, p)
		}
		if p, _ := c.Profile("dev"); p.AutoscalingMax != 0 || p.DBStorageAutoscaling {
			t.Errorf("%s: dev must stay fixed-size: %+v", name, p)
		}
	}
}

func TestAutoscalingProfileValidation(t *testing.T) {
	for _, y := range []string{
		"environments: {perf: {autoscaling_min: 5, autoscaling_max: 3}}\n",
		"environments: {perf: {autoscaling_min: 2}}\n",
		"environments: {perf: {autoscaling_max: -1}}\n",
	} {
		if _, err := loadYAML(t, y); err == nil {
			t.Errorf("%q must be rejected", strings.TrimSpace(y))
		}
	}
	if _, err := loadYAML(t, "environments: {perf: {autoscaling_min: 3, autoscaling_max: 10}}\n"); err != nil {
		t.Errorf("valid autoscaling profile rejected: %v", err)
	}
}

func TestAWSCLIRetryEnv(t *testing.T) {
	t.Setenv(AWSRetryModeEnv, "")
	t.Setenv(AWSMaxAttemptsEnv, "")
	got := strings.Join(AWSCLIRetryEnv([]string{"AWS_REGION=us-east-1"}), " ")
	if !strings.Contains(got, "AWS_RETRY_MODE=adaptive") || !strings.Contains(got, "AWS_MAX_ATTEMPTS=8") || !strings.Contains(got, "AWS_REGION=us-east-1") {
		t.Errorf("retry settings missing: %s", got)
	}
	got = strings.Join(AWSCLIRetryEnv([]string{"AWS_MAX_ATTEMPTS=3"}), " ")
	if strings.Count(got, "AWS_MAX_ATTEMPTS") != 1 || !strings.Contains(got, "AWS_MAX_ATTEMPTS=3") {
		t.Errorf("an explicit setting must win: %s", got)
	}
	t.Setenv(AWSRetryModeEnv, "standard")
	if got := strings.Join(AWSCLIRetryEnv(nil), " "); strings.Contains(got, "AWS_RETRY_MODE") {
		t.Errorf("the process environment must win: %s", got)
	}
}

// The shipped configurations call Claude through the Claude Code CLI directly (not the SubAPI
// gateway): default model, effort medium, 6m per call, 3 attempts.
func TestShippedConfigsUseClaudeCodeDirectly(t *testing.T) {
	for _, f := range []string{"infra-pilot.yaml", "infra-pilot.aws.yaml"} {
		c, err := Load(filepath.Join("..", "..", f))
		if err != nil {
			t.Fatal(err)
		}
		l := c.LLM
		if l.Provider != "claude-code" || l.Model != "" || l.BaseURL != "" || l.Effort != "medium" || l.Timeout != 6*time.Minute || c.LLM.RetryCount() != 2 {
			t.Errorf("%s: llm = %+v, retries %d", f, l, c.LLM.RetryCount())
		}
	}
	c, err := loadYAML(t, "iac: {binary: terraform}\n")
	if err != nil {
		t.Fatal(err)
	}
	if c.LLM.Provider != "claude-code" || c.LLM.RetryCount() != DefaultLLMRetries || DefaultLLMRetries != 2 {
		t.Errorf("built-in default provider %q retries %d", c.LLM.Provider, c.LLM.RetryCount())
	}
}
