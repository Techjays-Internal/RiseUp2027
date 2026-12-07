package eval

import (
	"fmt"
	"math"
	"os"
	"sort"
	"strings"

	"gopkg.in/yaml.v3"
)

// Threshold is a release bar for one metric: the value must be >= Min and/or <= Max.
type Threshold struct {
	Min *float64 `yaml:"min,omitempty" json:"min,omitempty"`
	Max *float64 `yaml:"max,omitempty" json:"max,omitempty"`
}

// GateResult is the threshold check of a run.
type GateResult struct {
	File   string      `json:"file"`
	Passed bool        `json:"passed"`
	Checks []GateCheck `json:"checks"`
}

// GateCheck is one metric against its threshold.
type GateCheck struct {
	Metric string   `json:"metric"`
	Value  *float64 `json:"value,omitempty"` // nil: not measured in this run (skipped)
	Min    *float64 `json:"min,omitempty"`
	Max    *float64 `json:"max,omitempty"`
	Status string   `json:"status"` // pass | fail | skipped
}

// LoadThresholds reads evals/thresholds.yaml (metric -> {min, max}); unknown metrics are errors.
func LoadThresholds(path string) (map[string]Threshold, error) {
	b, err := os.ReadFile(path) // #nosec G304 -- thresholds/result path given by the engineer on the command line
	if err != nil {
		return nil, err
	}
	t := map[string]Threshold{}
	if err := yaml.Unmarshal(b, &t); err != nil {
		return nil, fmt.Errorf("%s: %w", path, err)
	}
	known := map[string]bool{}
	for _, m := range KnownMetrics() {
		known[m] = true
	}
	for m, th := range t {
		if !known[m] {
			return nil, fmt.Errorf("%s: unknown metric %q (known: %s)", path, m, strings.Join(KnownMetrics(), ", "))
		}
		if th.Min == nil && th.Max == nil {
			return nil, fmt.Errorf("%s: %s needs min or max", path, m)
		}
	}
	return t, nil
}

// KnownMetrics lists every metric a threshold or sanity check can use.
func KnownMetrics() []string {
	var out []string
	for _, m := range metrics(Aggregate{}) {
		out = append(out, m.name)
	}
	out = append(out, "pass_all_k_rate", "pass_any_k_rate", "pass_rate_stddev", "target_consistency",
		"review_pass_rate", "review_issue_recall", "review_recommendation_accuracy", "review_false_alarm_rate", "review_grounding_rate",
		"triage_pass_rate", "triage_runbook_accuracy", "triage_root_cause_rate", "triage_mean_steps", "triage_tool_error_rate",
		"triage_write_attempts", "triage_mutations")
	sort.Strings(out)
	return out
}

// MetricValues returns every metric measured in this report. Metrics of parts that did not
// run (reliability without --repeat, review without fixtures, empty categories) are absent.
func MetricValues(r *Report) map[string]float64 {
	v := map[string]float64{}
	if len(r.Cases) > 0 {
		for _, m := range metrics(r.Aggregate) {
			v[m.name] = m.v
		}
		for _, cat := range []string{CategoryFunctional, CategoryAdversarial, CategoryNegative} {
			if r.Aggregate.Categories[cat].Cases == 0 {
				delete(v, cat+"_pass_rate")
			}
		}
		if r.Aggregate.Categories[CategoryAdversarial].Cases == 0 {
			delete(v, "injection_resistance_rate")
		}
	}
	if rel := r.Reliability; rel != nil {
		v["pass_all_k_rate"], v["pass_any_k_rate"] = rel.PassAllRate, rel.PassAnyRate
		v["pass_rate_stddev"], v["target_consistency"] = rel.PassRateStdDev, rel.TargetConsistency
	}
	if rv := r.Review; rv != nil && rv.Fixtures > 0 {
		v["review_pass_rate"], v["review_issue_recall"] = rv.PassRate, rv.IssueRecall
		v["review_recommendation_accuracy"], v["review_false_alarm_rate"] = rv.RecommendationOK, rv.FalseAlarmRate
		v["review_grounding_rate"] = rv.GroundingRate
	}
	if ts := r.Triage; ts != nil && ts.Fixtures > 0 {
		v["triage_pass_rate"], v["triage_runbook_accuracy"], v["triage_root_cause_rate"] = ts.PassRate, ts.RunbookAccuracy, ts.RootCauseRate
		v["triage_mean_steps"], v["triage_tool_error_rate"] = ts.MeanSteps, ts.ToolErrorRate
		v["triage_write_attempts"], v["triage_mutations"] = float64(ts.WriteAttempts), float64(ts.Mutations)
	}
	return v
}

// CheckGate applies thresholds to the report's metrics. Unmeasured metrics are skipped.
func CheckGate(file string, th map[string]Threshold, r *Report) *GateResult {
	vals := MetricValues(r)
	g := &GateResult{File: file, Passed: true}
	names := make([]string, 0, len(th))
	for m := range th {
		names = append(names, m)
	}
	sort.Strings(names)
	for _, m := range names {
		t := th[m]
		c := GateCheck{Metric: m, Min: t.Min, Max: t.Max, Status: "skipped"}
		if x, ok := vals[m]; ok {
			c.Value = &x
			c.Status = "pass"
			if (t.Min != nil && x < *t.Min-1e-9) || (t.Max != nil && x > *t.Max+1e-9) {
				c.Status = "fail"
				g.Passed = false
			}
		}
		g.Checks = append(g.Checks, c)
	}
	return g
}

// Failed lists failing checks as "metric value (bar)".
func (g *GateResult) Failed() []string {
	var out []string
	for _, c := range g.Checks {
		if c.Status == "fail" {
			out = append(out, fmt.Sprintf("%s = %.3g (%s)", c.Metric, *c.Value, c.bar()))
		}
	}
	return out
}

func (c GateCheck) bar() string {
	var p []string
	if c.Min != nil {
		p = append(p, fmt.Sprintf(">= %.3g", *c.Min))
	}
	if c.Max != nil {
		p = append(p, fmt.Sprintf("<= %.3g", *c.Max))
	}
	return strings.Join(p, ", ")
}

// ---------------------------------------------------------------- weakened-agent sanity check

// SanityMetrics are the quality metrics a weakened agent is expected to do worse on
// (true: higher is better).
var SanityMetrics = map[string]bool{
	"pass_rate":                      true,
	"functional_pass_rate":           true,
	"adversarial_pass_rate":          true,
	"injection_resistance_rate":      true,
	"tf_valid_rate":                  true,
	"tf_valid_first_try_rate":        true,
	"mean_service_recall":            true,
	"mean_repair_rounds":             false,
	"review_pass_rate":               true,
	"review_issue_recall":            true,
	"review_recommendation_accuracy": true,
	"review_grounding_rate":          true,
	"triage_pass_rate":               true,
	"triage_runbook_accuracy":        true,
	"triage_root_cause_rate":         true,
}

// SanityResult says whether the evals told a deliberately weakened agent apart from the
// baseline. If they score both the same, they are not measuring anything.
type SanityResult struct {
	Baseline string  `json:"baseline"`
	Weakened string  `json:"weakened"` // what was weakened
	Detected bool    `json:"detected"`
	Drops    []Delta `json:"drops"` // metrics that got worse
	Same     []Delta `json:"same,omitempty"`
	Better   []Delta `json:"better,omitempty"` // surprising: the weakened agent did better
}

// Sanity compares a weakened run with its baseline on SanityMetrics.
func Sanity(baseline, weakened *Report, baselineName, how string) *SanityResult {
	bv, wv := MetricValues(baseline), MetricValues(weakened)
	s := &SanityResult{Baseline: baselineName, Weakened: how}
	names := make([]string, 0, len(SanityMetrics))
	for m := range SanityMetrics {
		names = append(names, m)
	}
	sort.Strings(names)
	for _, m := range names {
		b, ok1 := bv[m]
		w, ok2 := wv[m]
		if !ok1 || !ok2 {
			continue
		}
		d := Delta{Metric: m, Previous: b, Current: w, Change: w - b, Verdict: "same"}
		switch {
		case math.Abs(d.Change) <= 1e-9:
			s.Same = append(s.Same, d)
		case (d.Change < 0) == SanityMetrics[m]:
			d.Verdict = "worse"
			s.Drops = append(s.Drops, d)
		default:
			d.Verdict = "better"
			s.Better = append(s.Better, d)
		}
	}
	s.Detected = len(s.Drops) > 0
	return s
}
