package build

// Stack settings for the compose-host runtime: the host writes its .env from the SSM parameters
// under /<name>/ (key = last path segment). infra-pilot makes sure every setting the spec names
// exists: secrets as SecureString with a generated random value, plain settings as String. Existing
// parameters are never overwritten, and values never appear in arguments or logs: each value is
// passed in a 0600 temporary file (--cli-input-json file://...) removed right after the call.

import (
	"context"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"os"
	"sort"
	"strings"
	"time"

	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/spec"
)

// minSecretLength is the shortest generated secret value.
const minSecretLength = 32

// Param is one stack setting (the value is held only for secrets' generation and plain settings).
type Param struct {
	Key    string
	Secure bool
	Length int    // secrets: generated length
	Value  string // plain settings only
}

// ParamReport lists parameter names by outcome (never values).
type ParamReport struct {
	Path     string   `json:"path"`
	Created  []string `json:"created,omitempty"`
	Existing []string `json:"existing,omitempty"`
	Skipped  []string `json:"skipped,omitempty"` // with the reason
}

// StackParams returns the stack-level settings of a compose-host app: one generated SecureString per
// spec secret, named after it (db-password -> DB_PASSWORD), which the compose files read through
// ${...} interpolation from the host's .env. Per-service env and secret_env are NOT written: compose
// already sets them on each service, and the .env is also read by the docker compose client itself,
// so a service setting such as DOCKER_HOST (a log viewer's socket proxy) would redirect compose
// (BOS dev run, 11 Dec). Service-level values that are missing are listed as skipped for the review.
func StackParams(s *spec.Spec) (params []Param, skipped []string) {
	seen := map[string]bool{}
	for _, sc := range s.Secrets {
		key := strings.ToUpper(strings.ReplaceAll(sc.Name, "-", "_"))
		if seen[key] {
			continue
		}
		seen[key] = true
		params = append(params, Param{Key: key, Secure: true, Length: max(sc.Length, minSecretLength)})
	}
	for _, sv := range s.Services {
		if s.EffectiveRuntime(sv) != ComposeHostRuntime {
			continue
		}
		for _, e := range sv.Env {
			skipped = append(skipped, sv.Name+"."+e.Name+" (service setting: set by the compose file, not the stack .env)")
		}
	}
	return params, skipped
}

// randomSecret returns n URL-safe characters from crypto/rand (safe unquoted in a compose .env).
func randomSecret(n int) (string, error) {
	b := make([]byte, n) // base64 of n bytes is longer than n characters
	if _, err := rand.Read(b); err != nil {
		return "", err
	}
	return base64.RawURLEncoding.EncodeToString(b)[:n], nil
}

// EnsureParameters creates the missing stack settings under /<name>/ (idempotent).
func (b *Builder) EnsureParameters(ctx context.Context, s *spec.Spec, name string) (*ParamReport, error) {
	path := "/" + name + "/"
	params, skipped := StackParams(s)
	rep := &ParamReport{Path: path, Skipped: skipped}
	if len(params) == 0 {
		return rep, nil
	}
	res, err := b.aws(ctx, "ssm", "get-parameters-by-path", "--path", path, "--recursive",
		"--query", "Parameters[].Name", "--output", "json")
	if err != nil {
		return rep, fmt.Errorf("stack settings: list %s: %w", path, err)
	}
	var names []string
	if out := strings.TrimSpace(res.Stdout); out != "" && out != "null" {
		if err := json.Unmarshal([]byte(out), &names); err != nil {
			return rep, fmt.Errorf("stack settings: list %s: %w", path, err)
		}
	}
	have := map[string]bool{}
	for _, n := range names {
		have[n] = true
	}
	for _, p := range params {
		full := path + p.Key
		if have[full] {
			rep.Existing = append(rep.Existing, p.Key)
			continue
		}
		created, err := b.putParameter(ctx, full, p)
		if err != nil {
			return rep, fmt.Errorf("stack settings: %s: %w", full, err)
		}
		if created {
			rep.Created = append(rep.Created, p.Key)
		} else {
			rep.Existing = append(rep.Existing, p.Key)
		}
	}
	sort.Strings(rep.Created)
	sort.Strings(rep.Existing)
	return rep, nil
}

// putParameter creates one parameter without overwriting; created is false when it already existed.
func (b *Builder) putParameter(ctx context.Context, full string, p Param) (created bool, err error) {
	in := map[string]string{"Name": full, "Type": "String", "Value": p.Value,
		"Description": "Stack setting managed by infra-pilot (compose-host .env)"}
	if p.Secure {
		v, err := randomSecret(p.Length)
		if err != nil {
			return false, err
		}
		in["Type"], in["Value"] = "SecureString", v
	}
	body, _ := json.Marshal(in)
	f, err := os.CreateTemp("", "infra-pilot-param-*.json") // created 0600
	if err != nil {
		return false, err
	}
	defer b.removeTemp(f.Name())
	if err := f.Chmod(0o600); err != nil {
		_ = f.Close() // the chmod error is the one reported
		return false, err
	}
	if _, err := f.Write(body); err != nil {
		_ = f.Close() // the write error is the one reported
		return false, err
	}
	if err := f.Close(); err != nil {
		return false, err
	}
	// No --overwrite: an existing parameter (created concurrently) is left as it is.
	_, err = b.run(ctx, execx.Cmd{Name: "aws", Args: []string{"ssm", "put-parameter", "--cli-input-json", "file://" + f.Name(),
		"--region", b.Cfg.Targets.AWS.Region}, Env: config.AWSCLIRetryEnv(b.Env), Timeout: 2 * time.Minute})
	if err != nil && strings.Contains(err.Error(), "ParameterAlreadyExists") {
		return false, nil
	}
	return err == nil, err
}

// removeTemp deletes a temporary parameter file (it may hold a generated secret) and warns on
// the build log when it cannot.
func (b *Builder) removeTemp(path string) {
	if err := os.Remove(path); err != nil && !os.IsNotExist(err) && b.Log != nil {
		fmt.Fprintf(b.Log, "warning: could not remove temporary parameter file %s: %v\n", path, err)
	}
}
