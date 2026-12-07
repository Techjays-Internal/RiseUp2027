// Package tf runs the Terraform (or OpenTofu) CLI with hard timeouts, parses state-lock
// errors, and summarises and fingerprints plans.
package tf

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/user"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"time"

	"infra-pilot/internal/execx"
)

type Runner struct {
	Targets []string // optional -target addresses for plan (two-stage Kubernetes bootstrap)
	Bin     string
	Dir     string
	Env     []string
	Timeout time.Duration
	Log     io.Writer
	// Parallelism is Terraform's -parallelism for plan and apply (default 30).
	Parallelism int
}

// providerCrash matches a Terraform provider plugin that stopped responding, seen on real AWS
// when the AWS provider refreshes many resources at once. Planning again with lower parallelism clears it.
var providerCrash = regexp.MustCompile(`(?i)Plugin did not respond|plugin crashed|rpc error: code = Unavailable|connection is shut down`)

// errorLine returns the first "Error: ..." line of Terraform output ("" if none).
func errorLine(out string) string {
	for _, l := range strings.Split(out, "\n") {
		if l = strings.TrimSpace(l); strings.HasPrefix(l, "Error: ") {
			return l
		}
	}
	return ""
}

func (r *Runner) parallelism() string {
	if r.Parallelism > 0 {
		return fmt.Sprintf("-parallelism=%d", r.Parallelism)
	}
	return "-parallelism=30"
}

func (r *Runner) run(ctx context.Context, args ...string) (execx.Result, error) {
	return r.runInterruptible(ctx, nil, args...)
}

func (r *Runner) runInterruptible(ctx context.Context, interrupt <-chan struct{}, args ...string) (execx.Result, error) {
	// TF_PLUGIN_CACHE_MAY_BREAK_DEPENDENCY_LOCK_FILE: reuse the cached provider even when a fresh
	// lock file lacks its checksum. Otherwise each init re-downloads the ~770 MB AWS provider and
	// rewrites the shared cache file in place, crashing other runs executing it ("Request cancelled").
	env := append(r.Env, "TF_IN_AUTOMATION=1", "TF_PLUGIN_CACHE_DIR="+PluginCacheDir(), "TF_PLUGIN_CACHE_MAY_BREAK_DEPENDENCY_LOCK_FILE=true")
	res, err := execx.Run(ctx, execx.Cmd{Name: r.Bin, Args: append(args, "-no-color"), Dir: r.Dir, Env: env, Timeout: r.Timeout, Log: r.Log, Interrupt: interrupt})
	if err != nil && !errors.Is(err, execx.ErrTimeout) {
		if info, ok := ParseLock(res.Stderr + "\n" + res.Stdout); ok {
			return res, &LockError{Info: info, Err: err}
		}
		if l := errorLine(res.Stderr + "\n" + res.Stdout); l != "" && !strings.Contains(err.Error(), l) {
			err = fmt.Errorf("%s (%w)", l, err)
		}
	}
	return res, err
}

// Init initialises the working directory. Terraform 1.17.2 was observed to hang when
// a module is added to an existing module manifest; on timeout the generated manifest
// is removed and init retried once with a shorter limit.
func (r *Runner) Init(ctx context.Context, backendConfig ...string) error {
	args := []string{"init", "-input=false"}
	if len(backendConfig) > 0 {
		// -reconfigure: the backend settings infra-pilot writes can change (e.g. retries) while the
		// state location (bucket, key) stays the same; without it Terraform stops with "Backend
		// configuration changed" and asks for a state migration that is not needed.
		args = append(args, "-reconfigure")
	}
	for _, b := range backendConfig {
		args = append(args, "-backend-config="+b)
	}
	// The hang hit every re-init (each cost the full 3-minute timeout): drop the manifest up front.
	// Modules are local paths, so Terraform rebuilds it in milliseconds.
	_ = os.Remove(filepath.Join(r.Dir, ".terraform", "modules", "modules.json"))
	unlock, err := lockPluginCache(ctx)
	if err != nil {
		return err
	}
	defer unlock()
	// 10 minutes: a first download of the AWS provider (~770 MB) can exceed 3, and a timeout that
	// kills Terraform mid-install leaves a broken binary in the shared cache.
	short := *r
	short.Timeout = 10 * time.Minute
	_, err = short.run(ctx, args...)
	if errors.Is(err, execx.ErrTimeout) {
		_ = os.Remove(filepath.Join(r.Dir, ".terraform", "modules", "modules.json"))
		_, err = short.run(ctx, args...)
	}
	if err == nil {
		// Keep the committed lock file usable on other platforms (CI on Linux): portablelock.go.
		if perr := r.EnsurePortableLock(ctx); perr != nil && r.Log != nil {
			fmt.Fprintf(r.Log, "infra-pilot: could not add cross-platform provider checksums: %v\n", perr)
		}
	}
	return err
}

// Diagnostic is one error or warning from `terraform validate -json`.
type Diagnostic struct {
	Severity string `json:"severity"`
	Summary  string `json:"summary"`
	Detail   string `json:"detail"`
	Range    *struct {
		Filename string `json:"filename"`
		Start    struct {
			Line int `json:"line"`
		} `json:"start"`
	} `json:"range"`
}

func (d Diagnostic) String() string {
	loc := ""
	if d.Range != nil {
		loc = fmt.Sprintf("%s:%d: ", d.Range.Filename, d.Range.Start.Line)
	}
	return fmt.Sprintf("%s%s: %s. %s", loc, d.Severity, d.Summary, strings.TrimSpace(d.Detail))
}

// Validate returns error diagnostics (empty when valid).
func (r *Runner) Validate(ctx context.Context) ([]Diagnostic, error) {
	res, err := r.run(ctx, "validate", "-json")
	var out struct {
		Valid       bool         `json:"valid"`
		Diagnostics []Diagnostic `json:"diagnostics"`
	}
	if jerr := json.Unmarshal([]byte(res.Stdout), &out); jerr != nil {
		if err != nil {
			return nil, err
		}
		return nil, fmt.Errorf("validate: unexpected output: %w", jerr)
	}
	var errs []Diagnostic
	for _, d := range out.Diagnostics {
		if d.Severity == "error" {
			errs = append(errs, d)
		}
	}
	return errs, nil
}

// FmtCheck returns files that are not canonically formatted.
func (r *Runner) FmtCheck(ctx context.Context) ([]string, error) {
	res, err := r.run(ctx, "fmt", "-check", "-list=true")
	files := strings.Fields(res.Stdout)
	if err != nil && len(files) == 0 {
		return nil, err
	}
	return files, nil
}

// Fmt formats files in place.
func (r *Runner) Fmt(ctx context.Context) error {
	_, err := r.run(ctx, "fmt")
	return err
}

// Plan writes a saved plan. destroy creates a destroy plan.
func (r *Runner) Plan(ctx context.Context, out string, destroy bool, varFiles ...string) error {
	args := []string{"plan", "-input=false", "-lock-timeout=60s", r.parallelism(), "-out=" + out}
	if destroy {
		args = append(args, "-destroy")
		args = append(args, r.destroyPlaceholders()...)
	}
	for _, f := range varFiles {
		args = append(args, "-var-file="+f)
	}
	for _, t := range r.Targets {
		args = append(args, "-target="+t)
	}
	res, err := r.run(ctx, args...)
	if err != nil && providerCrash.MatchString(err.Error()+"\n"+res.Stderr+"\n"+res.Stdout) && (r.Parallelism == 0 || r.Parallelism > 8) {
		if r.Log != nil {
			fmt.Fprintln(r.Log, "infra-pilot: the AWS provider stopped responding; planning again with -parallelism=8")
		}
		slow := *r
		slow.Parallelism = 8
		return slow.Plan(ctx, out, destroy, varFiles...)
	}
	return err
}

// StateList returns the addresses in the current state (empty for a new deployment).
func (r *Runner) StateList(ctx context.Context) ([]string, error) {
	quiet := *r
	quiet.Log = nil
	res, err := quiet.run(ctx, "state", "list")
	if err != nil {
		if strings.Contains(res.Stderr+res.Stdout, "No state file") {
			return nil, nil
		}
		return nil, err
	}
	return strings.Fields(res.Stdout), nil
}

// ShowJSON renders a saved plan as JSON.
func (r *Runner) ShowJSON(ctx context.Context, plan string) ([]byte, error) {
	quiet := *r
	quiet.Log = nil
	res, err := quiet.run(ctx, "show", "-json", plan)
	return []byte(res.Stdout), err
}

// Apply applies exactly the given saved plan.
func (r *Runner) Apply(ctx context.Context, plan string) error {
	return r.ApplyInterruptible(ctx, plan, nil)
}

// ApplyInterruptible is Apply that stops gracefully when interrupt is closed: Terraform gets
// SIGINT (it alone, not its providers), finishes the operations in flight, writes the state and
// releases the lock, then exits. The error then wraps execx.ErrInterrupted. Cancelling ctx (and
// the timeout) still kills the whole process group.
func (r *Runner) ApplyInterruptible(ctx context.Context, plan string, interrupt <-chan struct{}) error {
	_, err := r.runInterruptible(ctx, interrupt, "apply", "-input=false", "-lock-timeout=60s", r.parallelism(), plan)
	return err
}

// ForceUnlock releases the state lock with the given ID (terraform force-unlock -force). Only
// for a lock proven stale (see pipeline's lock release rules).
func (r *Runner) ForceUnlock(ctx context.Context, id string) error {
	_, err := r.run(ctx, "force-unlock", "-force", id)
	return err
}

// Output returns root module outputs.
func (r *Runner) Output(ctx context.Context) (map[string]json.RawMessage, error) {
	quiet := *r
	quiet.Log = nil
	res, err := quiet.run(ctx, "output", "-json")
	if err != nil {
		return nil, err
	}
	var raw map[string]struct {
		Value json.RawMessage `json:"value"`
	}
	if err := json.Unmarshal([]byte(res.Stdout), &raw); err != nil {
		return nil, err
	}
	out := map[string]json.RawMessage{}
	for k, v := range raw {
		out[k] = v.Value
	}
	return out, nil
}

// PluginCacheDir is one shared provider cache for every Terraform working directory
// (deployments, modules, tests). Providers are downloaded once and linked, which keeps
// the repository small (no ~750 MB copy per directory) and makes init fast.
// Override with TF_PLUGIN_CACHE_DIR.
func PluginCacheDir() string {
	if d := os.Getenv("TF_PLUGIN_CACHE_DIR"); d != "" {
		return d
	}
	home, err := os.UserHomeDir()
	if err != nil {
		return filepath.Join(os.TempDir(), "infra-pilot-terraform-plugins")
	}
	d := filepath.Join(home, ".cache", "infra-pilot", "terraform-plugins")
	_ = os.MkdirAll(d, 0o700)
	return d
}

// LockInfo is the "Lock Info" block of Terraform's "Error acquiring the state lock".
type LockInfo struct {
	ID        string
	Path      string
	Operation string // e.g. OperationTypeApply
	Who       string // user@host of the holder
	Version   string
	Created   string
}

// LockError is returned when Terraform could not acquire the state lock.
type LockError struct {
	Info LockInfo
	Err  error
}

func (e *LockError) Error() string {
	return fmt.Sprintf("state is locked (ID %s, held by %s, operation %s, since %s): %v", e.Info.ID, e.Info.Who, e.Info.Operation, e.Info.Created, e.Err)
}

func (e *LockError) Unwrap() error { return e.Err }

var lockField = regexp.MustCompile(`(?m)^[\s│]*(ID|Path|Operation|Who|Version|Created):\s*(.*?)\s*$`)

// ParseLock extracts the lock holder from Terraform's output when it failed to acquire the
// state lock. ok is false when the output is not a lock error or has no lock ID.
func ParseLock(out string) (LockInfo, bool) {
	if !strings.Contains(out, "Error acquiring the state lock") {
		return LockInfo{}, false
	}
	i := strings.Index(out, "Lock Info:")
	if i < 0 {
		return LockInfo{}, false
	}
	var info LockInfo
	for _, m := range lockField.FindAllStringSubmatch(out[i:], -1) {
		v := m[2]
		switch m[1] {
		case "ID":
			if info.ID == "" {
				info.ID = v
			}
		case "Path":
			info.Path = v
		case "Operation":
			info.Operation = v
		case "Who":
			info.Who = v
		case "Version":
			info.Version = v
		case "Created":
			info.Created = v
		}
	}
	return info, info.ID != ""
}

// LocalWho is how Terraform names a lock holder on this machine: user@hostname.
func LocalWho() string {
	name := ""
	if u, err := user.Current(); err == nil {
		name = u.Username
	}
	host, _ := os.Hostname()
	return name + "@" + host
}

// destroyPlaceholderVars are operator-supplied root inputs that only shape resources being created
// (e.g. who may reach a dev load balancer). A destroy plan must not fail because the operator's
// shell lacks them, so a harmless documentation-range value (RFC 5737) is passed when unset.
var destroyPlaceholderVars = map[string]string{"operator_cidrs": `["192.0.2.1/32"]`}

func (r *Runner) destroyPlaceholders() []string {
	var out []string
	for name, val := range destroyPlaceholderVars {
		if envHas(r.Env, "TF_VAR_"+name) || os.Getenv("TF_VAR_"+name) != "" || !rootDeclares(r.Dir, name) {
			continue
		}
		out = append(out, "-var="+name+"="+val)
	}
	sort.Strings(out)
	return out
}

func envHas(env []string, key string) bool {
	for _, e := range env {
		if k, v, ok := strings.Cut(e, "="); ok && k == key && v != "" {
			return true
		}
	}
	return false
}

// rootDeclares reports whether a root module's .tf files declare variable "<name>".
func rootDeclares(dir, name string) bool {
	files, _ := filepath.Glob(filepath.Join(dir, "*.tf"))
	needle := `variable "` + name + `"`
	for _, f := range files {
		if b, err := os.ReadFile(f); err == nil && strings.Contains(string(b), needle) { // #nosec G304 -- root module files
			return true
		}
	}
	return false
}
