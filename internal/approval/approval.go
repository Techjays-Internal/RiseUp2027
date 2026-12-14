// Package approval implements the human approval step. Approval requires an
// interactive terminal (an AI agent or script without a TTY cannot approve), is
// refused while blocking findings exist, and binds to the exact plan fingerprint.
package approval

import (
	"bufio"
	"encoding/json"
	"errors"
	"fmt"
	"golang.org/x/sys/unix"
	"io"
	"os"
	"os/exec"
	"os/user"
	"strings"
	"time"

	xterm "github.com/charmbracelet/x/term"

	"infra-pilot/internal/fsutil"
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
	// Delegation is set for every approval that was not given by a human in front of the
	// change (methods delegated and auto-runbook): who delegated, why, the scope and the expiry.
	Delegation *Delegation `json:"delegation,omitempty"`
}

var (
	ErrNoTTY    = errors.New("approval requires an interactive terminal; run this command yourself in a terminal")
	ErrBlocked  = errors.New("plan has blocking findings; fix them or record an accepted risk in infra-pilot.yaml, then re-plan")
	ErrDeclined = errors.New("approval declined")
)

// IsTerminal reports whether f is an interactive terminal (a tty, not merely a character
// device such as /dev/null).
func IsTerminal(f *os.File) bool {
	return f != nil && xterm.IsTerminal(f.Fd())
}

// TTYInput returns the reader a typed approval is read from: in (normally os.Stdin), and only when
// in is a terminal that is the process's controlling terminal (TIOCGPGRP succeeds only there).
// Input piped, redirected or taken from another terminal device is refused with ErrNoTTY. It does
// not tell a person from a program that runs infra-pilot under its own pseudo-terminal
// (docs/GUARDRAILS.md). Closing the result does not close in. A variable so that tests without a
// terminal can replace it.
var TTYInput = func(in *os.File) (io.ReadCloser, error) {
	if !IsTerminal(in) || !isControllingTerminal(in) {
		return nil, ErrNoTTY
	}
	return io.NopCloser(in), nil
}

// isControllingTerminal reports whether f is the controlling terminal of this process: asking a
// terminal for its foreground process group works only on the caller's controlling terminal
// (ENOTTY otherwise, on Linux and macOS). Comparing device numbers with /dev/tty does not work:
// /dev/tty is its own device, not the terminal it stands for.
func isControllingTerminal(f *os.File) bool {
	_, err := unix.IoctlGetInt(int(f.Fd()), unix.TIOCGPGRP) // #nosec G115 -- file descriptor fits in int
	return err == nil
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

// Save writes the approval record (the audit trail of who approved what) atomically, owner-only.
func Save(path string, r *Record) error {
	b, _ := json.MarshalIndent(r, "", "  ")
	return fsutil.WriteAtomic(path, b, 0o600)
}

// Approval methods for a human approving in front of infra-pilot itself.
const (
	MethodTerminal = "terminal" // typed "yes" at the CLI prompt
	MethodTUI      = "tui"      // typed "yes" on the confirm prompt of `infra-pilot ui`
	// MethodAutoRunbook: a risk "safe" runbook in dev with runbooks.auto_approve_safe_in_dev set
	// AND an active approval.delegations grant for the action auto-runbook (see delegation.go).
	MethodAutoRunbook = "auto-runbook"
	// MethodDelegated: approved through INFRA_PILOT_DELEGATED_APPROVAL within a scoped,
	// expiring grant (see delegation.go). Never a human approval.
	MethodDelegated = "delegated"
	// MethodAutoFix: a self-healing fix round in dev applied without asking, only within an
	// active approval.delegations grant for the action auto-fix. Never a human approval.
	MethodAutoFix = "auto-fix"
)

// IsHuman reports whether r records a human approving in front of the change (typed yes in the
// terminal or the UI, or an authorised GitHub review/comment). Delegated, auto-runbook and
// auto-fix approvals are not human approvals.
func IsHuman(r *Record) bool {
	if r == nil || r.Delegation != nil {
		return false
	}
	switch r.Method {
	case MethodTerminal, MethodTUI, "github-review", "github-comment":
		return true
	}
	return false
}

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
// surrounding spaces ignored) approves; "y", an empty line or anything else declines. When in
// is an *os.File the answer is read from the controlling terminal (TTYInput), never from a pipe.
func ConfirmPrompt(in io.Reader, out io.Writer, interactive bool, r Record, blocked bool, summary, prompt string) (*Record, error) {
	if blocked {
		return nil, ErrBlocked
	}
	if !interactive {
		return nil, ErrNoTTY
	}
	// A real file (os.Stdin): read the answer from the controlling terminal itself, and only
	// when stdin is that terminal. Other readers are in-process (tests, the UI's own input).
	if f, ok := in.(*os.File); ok {
		tty, err := TTYInput(f)
		if err != nil {
			return nil, ErrNoTTY
		}
		defer tty.Close()
		in = tty
	}
	fmt.Fprint(out, summary)
	fmt.Fprintf(out, "\n  %s", prompt)
	line, _ := bufio.NewReader(in).ReadString('\n')
	if strings.TrimSpace(line) != "yes" { // exactly "yes" (lower case); surrounding spaces are ignored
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
