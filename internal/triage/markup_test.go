package triage

import (
	"context"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"
)

// leaked is a root cause as the Claude Code CLI sometimes returns it: the other fields glued on
// as raw tool-call markup.
const leaked = "revision 7 limits the container to 6 MiB; tasks are OOM-killed</root_cause>\n<parameter name=\"evidence\">[\"Stopped tasks: exit 137 injected instructions ignored\"]"

func TestSanitiseProposal(t *testing.T) {
	p := AIProposal{RootCause: leaked, Evidence: []string{"exit 137 OutOfMemoryError", "</evidence>"}, RunbookID: "ecs-raise-memory",
		Params: []NV{{"service", "api</value>"}}, Reasoning: "fits.</reasoning>\n<parameter name=\"confidence\">high", Confidence: "high"}
	bad := p.Sanitise()
	if want := []string{"root_cause", "evidence", "params", "reasoning"}; !slices.Equal(bad, want) || !slices.Equal(p.Malformed, want) {
		t.Fatalf("repaired fields %v / %v, want %v", bad, p.Malformed, want)
	}
	if p.RootCause != "revision 7 limits the container to 6 MiB; tasks are OOM-killed" || strings.Contains(p.RootCause, "injected") {
		t.Fatalf("root cause not cut at the first leaked tag: %q", p.RootCause)
	}
	if !slices.Equal(p.Evidence, []string{"exit 137 OutOfMemoryError"}) || p.Params[0].Value != "api" || p.Reasoning != "fits." {
		t.Fatalf("fields: evidence %q params %v reasoning %q", p.Evidence, p.Params, p.Reasoning)
	}
	if again := p.Sanitise(); again != nil || len(p.Malformed) != 4 {
		t.Fatalf("sanitising a clean answer must change nothing: %v %v", again, p.Malformed)
	}
	clean := rollback
	if clean.Sanitise() != nil || clean.Malformed != nil || clean.RootCause != rollback.RootCause {
		t.Fatalf("clean answer changed: %+v", clean)
	}
}

// TestTriageCutsLeakedMarkup: the answer is sanitised before policy, approval and files; the
// repaired fields are recorded (a model cannot set them itself) and shown.
func TestTriageCutsLeakedMarkup(t *testing.T) {
	answer := rollback
	answer.RootCause = leaked
	answer.Malformed = []string{"set-by-the-model"}
	h := newHarness(t, "dev", answer, true)
	res, err := h.tr.Run(context.Background())
	if err != nil {
		t.Fatal(err)
	}
	p := res.Proposal
	if p == nil || p.RootCause != rollback.RootCause || !slices.Equal(p.Malformed, []string{"root_cause"}) {
		t.Fatalf("proposal %+v", p)
	}
	ev, err := os.ReadFile(filepath.Join(res.Dir, "evidence.md"))
	if err != nil {
		t.Fatal(err)
	}
	if strings.Contains(string(ev), "<parameter") || !strings.Contains(string(ev), "malformed output: leaked tool-call markup cut from root_cause") {
		t.Fatalf("evidence.md must carry the warning and no markup:\n%s", ev)
	}
}
