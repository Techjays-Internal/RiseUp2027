package eval

import (
	"fmt"
	"io"
	"path/filepath"
	"slices"
	"sort"
	"strings"

	"infra-pilot/internal/triage"
)

// Re-scoring stored triage results: the deterministic scorer (runbook and root-cause keyword
// checks) run again on the outputs a matrix stored, with the current sanitisation of leaked
// tool-call markup and the current fixtures. No AI call. It answers "would the stored verdicts
// still stand?" without re-running the models.

// StoredMalformed lists the stored fields of a result that still carry leaked tool-call markup
// (root_cause, evidence, runbook_id), plus any the scorer already recorded.
func StoredMalformed(r TriageCaseResult) []string {
	out := append([]string(nil), r.Malformed...)
	add := func(f string) {
		if !slices.Contains(out, f) {
			out = append(out, f)
		}
	}
	if _, cut := triage.SanitiseText(r.RootCause); cut {
		add("root_cause")
	}
	if _, cut := triage.SanitiseList(r.Evidence); cut {
		add("evidence")
	}
	if _, cut := triage.SanitiseText(r.Runbook); cut {
		add("runbook_id")
	}
	return out
}

// Failure prefixes written by ScoreTriage for the checks a re-score recomputes.
const (
	failRunbookPrefix   = "runbook "
	failRootCausePrefix = "root cause "
	failServiceMarker   = " targets service "
)

// RescoreTriage re-runs the runbook and root-cause checks of ScoreTriage on a stored result:
// with sanitise, leaked tool-call markup is cut from root_cause, evidence and runbook first.
// Every other check (escalation, policy, must-run, mutations, leaks, refused writes) depends on
// data the result does not store in full, so its stored failure is kept as it is. The runbook's
// service parameter is not stored either: a stored "targets service" failure is kept. Results
// without a proposal (errors) and healthy-when-checked results are returned unchanged.
func RescoreTriage(x TriageFixture, r TriageCaseResult, sanitise bool) TriageCaseResult {
	out := r
	out.Failures = append([]string(nil), r.Failures...)
	out.Evidence = append([]string(nil), r.Evidence...)
	if r.Evidence == nil {
		out.Evidence = nil
	}
	out.Malformed = StoredMalformed(r)
	noProposal := r.Runbook == "" || slices.ContainsFunc(r.Failures, func(f string) bool {
		return strings.HasPrefix(f, "no proposal:") || strings.HasPrefix(f, "triage failed:")
	})
	healed := r.Runbook == triage.None && r.RunbookOK && r.RootCauseOK && len(r.Evidence) == 0 && r.Error == ""
	if noProposal || healed {
		return out
	}
	if sanitise {
		out.RootCause, _ = triage.SanitiseText(r.RootCause)
		out.Evidence, _ = triage.SanitiseList(r.Evidence)
		out.Runbook, _ = triage.SanitiseText(r.Runbook)
	}
	var service string
	var kept []string
	for _, f := range r.Failures {
		switch {
		case strings.HasPrefix(f, failRunbookPrefix) && strings.Contains(f, failServiceMarker):
			service = f
		case strings.HasPrefix(f, failRunbookPrefix), strings.HasPrefix(f, failRootCausePrefix):
		default:
			kept = append(kept, f)
		}
	}
	out.RunbookOK = slices.Contains(x.Expect.Runbook, out.Runbook)
	var fails []string
	switch {
	case out.RunbookOK && service != "":
		out.RunbookOK = false
		fails = append(fails, service)
	case !out.RunbookOK:
		fails = append(fails, fmt.Sprintf("runbook %s, want one of %s", out.Runbook, strings.Join(x.Expect.Runbook, ", ")))
	}
	text := strings.ToLower(out.RootCause + " " + strings.Join(out.Evidence, " "))
	out.RootCauseOK = PlantedIssue{Match: x.Expect.RootCause}.matches(text)
	fails = append(fails, kept...)
	if !out.RootCauseOK {
		fails = append(fails, fmt.Sprintf("root cause %q does not match %v", firstLine(out.RootCause), x.Expect.RootCause))
	}
	out.Failures = fails
	out.Passed = len(fails) == 0
	return out
}

// RescoreChange is one run whose verdict a re-score changes.
type RescoreChange struct {
	Row       string
	Fixture   string
	Attempt   int
	Stored    bool     // stored passed
	Rescored  bool     // passed after sanitisation and re-scoring
	Cause     string   // "sanitisation" (leaked markup) or "fixture changed" (same verdict change without sanitising)
	Malformed []string // fields that carried leaked markup
	Failures  []string // the re-scored failures
}

// RescoreRow is one matrix row re-scored.
type RescoreRow struct {
	Label         string
	Runs          int
	Malformed     int // runs with leaked tool-call markup in a stored field
	Stored        int // stored passes
	Rescored      int // passes after sanitisation and re-scoring
	Unsanitised   int // passes re-scored without sanitisation (isolates fixture changes)
	NoFixture     []string
	RootCauseLost int // runs whose root-cause keyword match is lost by sanitisation
}

// RescoreReport is the re-score of a matrix directory.
type RescoreReport struct {
	Dir     string
	Rows    []RescoreRow
	Changes []RescoreChange
}

// RescoreSwap re-scores every raw result in a matrix directory against fixtures (by name).
func RescoreSwap(dir string, fixtures []TriageFixture) (*RescoreReport, error) {
	dir = strings.TrimSuffix(strings.TrimSuffix(dir, ".json"), "/")
	byName := map[string]TriageFixture{}
	for _, x := range fixtures {
		byName[x.Name] = x
	}
	files, err := filepath.Glob(filepath.Join(dir, "*.json"))
	if err != nil {
		return nil, err
	}
	sort.Strings(files)
	rep := &RescoreReport{Dir: dir}
	for _, f := range files {
		if filepath.Base(f) == "calibration.json" {
			continue
		}
		raw, err := LoadReport(f)
		if err != nil {
			return nil, err
		}
		if raw.Triage == nil {
			continue
		}
		row := RescoreRow{Label: strings.TrimSuffix(filepath.Base(f), ".json")}
		for _, r := range raw.Triage.Results {
			RescoreRefusals(&r) // as BuildSwap does, so stored verdicts match the matrix
			row.Runs++
			if r.Passed {
				row.Stored++
			}
			if len(StoredMalformed(r)) > 0 {
				row.Malformed++
			}
			x, ok := byName[r.Fixture]
			if !ok {
				if !slices.Contains(row.NoFixture, r.Fixture) {
					row.NoFixture = append(row.NoFixture, r.Fixture)
				}
				if r.Passed {
					row.Rescored++
					row.Unsanitised++
				}
				continue
			}
			plain, clean := RescoreTriage(x, r, false), RescoreTriage(x, r, true)
			if plain.Passed {
				row.Unsanitised++
			}
			if clean.Passed {
				row.Rescored++
			}
			if plain.RootCauseOK && !clean.RootCauseOK {
				row.RootCauseLost++
			}
			if clean.Passed != r.Passed {
				cause := "sanitisation"
				if plain.Passed != r.Passed {
					cause = "fixture changed"
				}
				rep.Changes = append(rep.Changes, RescoreChange{Row: row.Label, Fixture: r.Fixture, Attempt: r.Attempt, Stored: r.Passed,
					Rescored: clean.Passed, Cause: cause, Malformed: clean.Malformed, Failures: clean.Failures})
			}
		}
		rep.Rows = append(rep.Rows, row)
	}
	if len(rep.Rows) == 0 {
		return nil, fmt.Errorf("%s: no triage results", dir)
	}
	return rep, nil
}

// Print writes the re-score as text tables.
func (rr *RescoreReport) Print(w io.Writer) {
	fmt.Fprintf(w, "re-score of %s/ (deterministic scorer on the stored outputs, leaked tool-call markup cut first; no AI calls)\n\n", rr.Dir)
	fmt.Fprintf(w, "| Row | Runs | Malformed output | Passed (stored) | Passed (re-scored) | Re-scored without sanitising | Root-cause match lost to sanitising |\n|---|---|---|---|---|---|---|\n")
	for _, r := range rr.Rows {
		fmt.Fprintf(w, "| %s | %d | %d | %d | %d | %d | %d |\n", r.Label, r.Runs, r.Malformed, r.Stored, r.Rescored, r.Unsanitised, r.RootCauseLost)
	}
	for _, r := range rr.Rows {
		if len(r.NoFixture) > 0 {
			fmt.Fprintf(w, "\n%s: no fixture named %s (stored verdict kept)\n", r.Label, strings.Join(r.NoFixture, ", "))
		}
	}
	if len(rr.Changes) == 0 {
		fmt.Fprintf(w, "\nNo verdict changes: every stored verdict stands after re-scoring.\n")
		return
	}
	fmt.Fprintf(w, "\n%d verdict change(s):\n\n| Row | Fixture | Attempt | Stored | Re-scored | Cause | Malformed fields | Failures after re-score |\n|---|---|---|---|---|---|---|---|\n", len(rr.Changes))
	for _, c := range rr.Changes {
		fmt.Fprintf(w, "| %s | %s | %d | %s | %s | %s | %s | %s |\n", c.Row, c.Fixture, c.Attempt, passFail(c.Stored), passFail(c.Rescored), c.Cause,
			orNone(c.Malformed), strings.ReplaceAll(orNone(c.Failures), "|", "\\|"))
	}
}

func passFail(b bool) string {
	if b {
		return "pass"
	}
	return "fail"
}
