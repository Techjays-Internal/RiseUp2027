// Package approval implements the human approval step. Approval requires an
// interactive terminal (an AI agent or script without a TTY cannot approve), is
// refused while blocking findings exist, and binds to the exact plan fingerprint.
package approval

import (
	"bufio"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"os/user"
	"strings"
	"time"
)

type Record struct {
	RunID          string    `json:"run_id"`
	App            string    `json:"app"`
	Environment    string    `json:"environment"`
	Fingerprint    string    `json:"plan_fingerprint"`
	Approver       string    `json:"approver"`
	ApprovedAt     time.Time `json:"approved_at"`
	Recommendation string    `json:"ai_recommendation"`
	// ViewsOpened records what the approver looked at before approving (audit).
	ViewsOpened []string `json:"views_opened,omitempty"`
	// Method is how approval was given: terminal | tui | github-review | github-comment | delegated | auto-fix.
	Method string `json:"method,omitempty"`
	// Reference identifies the approval, e.g. the pull request and review id.
	Reference string `json:"reference,omitempty"`
}

var (
	ErrNoTTY    = errors.New("approval requires an interactive terminal; run this command yourself in a terminal")
	ErrBlocked  = errors.New("plan has blocking findings; fix them or record an accepted risk in infra-pilot.yaml, then re-plan")
	ErrDeclined = errors.New("approval declined")
)

// IsTerminal reports whether f is an interactive terminal.
func IsTerminal(f *os.File) bool {
	st, err := f.Stat()
	return err == nil && st.Mode()&os.ModeCharDevice != 0
}

// Verify checks that the plan about to be applied is the one that was approved.
func Verify(r *Record, fingerprint string) error {
	if r == nil {
		return errors.New("no approval record")
	}
	// An empty fingerprint on either side never matches: a record without one (hand-edited or
	// truncated) must not approve a plan whose fingerprint could not be computed.
	if strings.TrimSpace(r.Fingerprint) == "" || strings.TrimSpace(fingerprint) == "" {
		return errors.New("approval record or plan has no fingerprint; re-plan and approve again")
	}
	if r.Fingerprint != fingerprint {
		return fmt.Errorf("plan changed after approval (approved %s, now %s); re-plan and approve again", short(r.Fingerprint), short(fingerprint))
	}
	return nil
}

// short returns the first 16 characters of a fingerprint for messages (no panic on short input).
func short(fp string) string {
	if len(fp) > 16 {
		return fp[:16]
	}
	return fp
}

// Approver identifies the approving engineer (git user, else OS user).
func Approver() string {
	if out, err := exec.Command("git", "config", "user.name").Output(); err == nil {
		if n := strings.TrimSpace(string(out)); n != "" {
			return n
		}
	}
	if u, err := user.Current(); err == nil {
		return u.Username
	}
	return "unknown"
}

func Save(path string, r *Record) error {
	b, _ := json.MarshalIndent(r, "", "  ")
	return os.WriteFile(path, b, 0o600)
}

// Approval methods for a human approving in front of infra-pilot itself.
const (
	MethodTerminal = "terminal" // typed "yes" at the CLI prompt
	MethodTUI      = "tui"      // typed "yes" on the confirm prompt of `infra-pilot ui`
	// MethodAutoRunbook: a risk "safe" runbook in dev with runbooks.auto_approve_safe_in_dev set.
	MethodAutoRunbook = "auto-runbook"
)

// Verbs for Confirm besides apply and destroy: running a triage runbook and injecting a demo fault.
const (
	VerbRunbook = "runbook"
	VerbFault   = "fault"
)

// Confirm shows a short summary (with a link to the full review) and asks for a typed "yes".
// It still requires an interactive terminal and refuses blocked plans; the caller verifies
// the plan fingerprint before applying.
func Confirm(in io.Reader, out io.Writer, interactive bool, r Record, blocked bool, summary, verb string) (*Record, error) {
	return ConfirmPrompt(in, out, interactive, r, blocked, summary, Prompt(verb, ""))
}

// Prompt is the question for a verb. where names the target for apply and destroy
// (e.g. "AWS"); "" gives the generic wording.
func Prompt(verb, where string) string {
	q := "Approve and apply this plan?"
	switch verb {
	case "destroy":
		q = "Approve and DESTROY this deployment?"
		if where != "" {
			q = "DESTROY " + where + "?"
		}
	case VerbRunbook:
		q = "Approve and run this runbook?"
	case VerbFault:
		q = "Approve and INJECT this demo fault?"
	default:
		if where != "" {
			q = "Approve and deploy to " + where + "?"
		}
	}
	return q + " [yes / no] › "
}

// ConfirmPrompt is Confirm with the question given. Only an exact typed "yes" (any case,
// surrounding spaces ignored) approves; "y", an empty line or anything else declines.
func ConfirmPrompt(in io.Reader, out io.Writer, interactive bool, r Record, blocked bool, summary, prompt string) (*Record, error) {
	if blocked {
		return nil, ErrBlocked
	}
	if !interactive {
		return nil, ErrNoTTY
	}
	fmt.Fprint(out, summary)
	fmt.Fprintf(out, "\n  %s", prompt)
	line, _ := bufio.NewReader(in).ReadString('\n')
	if !strings.EqualFold(strings.TrimSpace(line), "yes") {
		return nil, ErrDeclined
	}
	return grant(r, MethodTerminal), nil
}

// Ask is Confirm for the full-screen UI: decide shows the summary and returns true only when
// the human explicitly approved (it never approves by default). The same rules apply as in the
// terminal: blocked plans are refused before anything is shown, and a terminal is required.
func Ask(interactive bool, r Record, blocked bool, decide func() (bool, error)) (*Record, error) {
	if blocked {
		return nil, ErrBlocked
	}
	if !interactive {
		return nil, ErrNoTTY
	}
	ok, err := decide()
	if err != nil {
		return nil, fmt.Errorf("approval: %w", err)
	}
	if !ok {
		return nil, ErrDeclined
	}
	return grant(r, MethodTUI), nil
}

// grant records a human approval: who (git user, else OS user), when, what they saw, and how.
func grant(r Record, method string) *Record {
	r.Approver = Approver()
	r.ApprovedAt = time.Now().UTC()
	r.ViewsOpened = append(r.ViewsOpened, "summary", "review link")
	r.Method = method
	return &r
}

// DelegatedEnv grants a time-boxed, app-scoped approval to an automated operator, given
// explicitly by the engineer for local emulator test runs only. Format: "<app>|<authorization text>".
const DelegatedEnv = "INFRA_PILOT_DELEGATED_APPROVAL"

// Delegated returns an approval record when DelegatedEnv authorizes exactly this app and the
// target is a local emulator, or a real cloud the engineer opted this app into (realAllowed,
// from approval.delegated_real_cloud_apps). Blocked plans are never approved. ok is false when
// not delegated.
func Delegated(r Record, blocked, emulator, realAllowed bool) (rec *Record, ok bool, err error) {
	v := strings.TrimSpace(os.Getenv(DelegatedEnv))
	if v == "" {
		return nil, false, nil
	}
	app, text, found := strings.Cut(v, "|")
	switch {
	case !found || strings.TrimSpace(text) == "":
		return nil, true, fmt.Errorf("%s must be \"<app>|<authorization text>\"", DelegatedEnv)
	case app != r.App:
		return nil, true, fmt.Errorf("delegated approval covers %q, not %q", app, r.App)
	case !emulator && !realAllowed:
		return nil, true, fmt.Errorf("delegated approval is limited to local emulator targets (real cloud needs approval.delegated_real_cloud_apps)")
	case blocked:
		return nil, true, ErrBlocked
	}
	r.Approver = "claude (delegated)"
	r.ApprovedAt = time.Now().UTC()
	r.Method = "delegated"
	r.Reference = strings.TrimSpace(text)
	return &r, true, nil
}
