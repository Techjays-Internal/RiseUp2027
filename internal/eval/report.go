package eval

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"time"
)

// Report is one eval run: every case result, the aggregate and (optionally) the comparison
// with a previous run.
type Report struct {
	Version   string    `json:"version"`
	Started   time.Time `json:"started"`
	Mode      string    `json:"mode"`
	Provider  string    `json:"provider"`
	Model     string    `json:"model,omitempty"`
	Effort    string    `json:"effort,omitempty"`
	Weakened  bool      `json:"weakened,omitempty"` // sanity run with a deliberately weakened agent
	Repeats   int       `json:"repeats,omitempty"`
	Cases     []Result  `json:"cases"`
	Aggregate Aggregate `json:"aggregate"`
	// Reliability is set when the suite ran more than once (--repeat).
	Reliability *Reliability `json:"reliability,omitempty"`
	// Review is the AI risk-review suite (evals/review/*.yaml).
	Review *ReviewSuite `json:"review,omitempty"`
	// Triage is the alert-triage suite (evals/triage/*.yaml).
	Triage *TriageSuite `json:"triage,omitempty"`
	// Gate is the threshold check (evals/thresholds.yaml).
	Gate *GateResult `json:"gate,omitempty"`
	// Sanity is the weakened-agent check against a baseline run.
	Sanity   *SanityResult `json:"sanity,omitempty"`
	Compared *Comparison   `json:"compared,omitempty"`
}

// Comparison is the change against a previous run (evidence of improvement or regression).
type Comparison struct {
	Previous string       `json:"previous"` // file name
	Deltas   []Delta      `json:"deltas"`
	Cases    []CaseChange `json:"cases,omitempty"`
}

// CaseChange is a case whose pass/fail or repair count changed between runs.
type CaseChange struct {
	Case        string `json:"case"`
	WasPassed   bool   `json:"was_passed"`
	NowPassed   bool   `json:"now_passed"`
	WasRepairs  int    `json:"was_repairs"`
	NowRepairs  int    `json:"now_repairs"`
	WasBlocking int    `json:"was_blocking"`
	NowBlocking int    `json:"now_blocking"`
}

// LoadReport reads a previous JSON report.
func LoadReport(path string) (*Report, error) {
	b, err := os.ReadFile(path) // #nosec G304 -- result path given by the engineer on the command line
	if err != nil {
		return nil, err
	}
	r := &Report{}
	if err := json.Unmarshal(b, r); err != nil {
		return nil, fmt.Errorf("%s: %w", path, err)
	}
	return r, nil
}

// CompareWith fills r.Compared against prev (aggregate deltas and per-case changes for
// cases present in both runs).
func (r *Report) CompareWith(prev *Report, name string) {
	c := &Comparison{Previous: name, Deltas: Compare(prev.Aggregate, r.Aggregate)}
	was := map[string]Result{}
	for _, x := range prev.Cases {
		if _, ok := was[x.Case]; !ok {
			was[x.Case] = x
		}
	}
	seen := map[string]bool{}
	for _, x := range r.Cases {
		p, ok := was[x.Case]
		if !ok || seen[x.Case] {
			continue
		}
		seen[x.Case] = true
		if p.Passed != x.Passed || p.Terraform.RepairRounds != x.Terraform.RepairRounds || p.Gates.Blocking != x.Gates.Blocking {
			c.Cases = append(c.Cases, CaseChange{Case: x.Case, WasPassed: p.Passed, NowPassed: x.Passed,
				WasRepairs: p.Terraform.RepairRounds, NowRepairs: x.Terraform.RepairRounds, WasBlocking: p.Gates.Blocking, NowBlocking: x.Gates.Blocking})
		}
	}
	r.Compared = c
}

// Write saves <base>.json and <base>.md and returns both paths.
func (r *Report) Write(base string) (string, string, error) {
	if err := os.MkdirAll(filepath.Dir(base), 0o755); err != nil { // #nosec G301 -- evals/results is committed to the repository; results hold scores, no secrets
		return "", "", err
	}
	b, err := json.MarshalIndent(r, "", "  ")
	if err != nil {
		return "", "", err
	}
	js, md := base+".json", base+".md"
	if err := os.WriteFile(js, append(b, '\n'), 0o644); err != nil { // #nosec G306 -- committed eval result (scores only, no secrets)
		return "", "", err
	}
	return js, md, os.WriteFile(md, []byte(r.Markdown()), 0o644) // #nosec G306 -- committed eval result (scores only, no secrets)
}

func pct(f float64) string { return fmt.Sprintf("%.0f%%", f*100) }

func yes(b bool) string {
	if b {
		return "yes"
	}
	return "no"
}

// Markdown renders the summary: one row per case, the aggregate and the comparison.
func (r *Report) Markdown() string {
	var b strings.Builder
	fmt.Fprintf(&b, "# infra-pilot eval: %s (%s mode)\n\n", r.Started.Format("2006-01-02 15:04 UTC"), r.Mode)
	fmt.Fprintf(&b, "Version `%s` · AI `%s` %s (effort %s) · %d case result(s)", r.Version, r.Provider, r.Model, orDefault(r.Effort, "default"), len(r.Cases))
	if r.Repeats > 1 {
		fmt.Fprintf(&b, " · suite run %d times", r.Repeats)
	}
	if r.Weakened {
		b.WriteString(" · **weakened agent (sanity run)**")
	}
	b.WriteString("\n\n")
	if r.Gate != nil {
		verdict := "**PASSED**"
		if !r.Gate.Passed {
			verdict = "**FAILED**: " + strings.Join(r.Gate.Failed(), "; ")
		}
		fmt.Fprintf(&b, "Release gate (`%s`): %s\n\n", r.Gate.File, verdict)
	}
	b.WriteString("| Case | Target | Target OK | Spec | Services P/R | Public R | Datastores R | TF valid | 1st try | Repairs | Guard | Blocking | Advisory | Review | AI calls | Tokens | Cost | Time | Result |\n")
	b.WriteString("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|\n")
	for _, c := range r.Cases {
		review := "n/a"
		if c.Review != nil {
			review = c.Review.Recommendation + " (" + c.Review.Risk + ")"
		}
		res := "PASS"
		if !c.Passed {
			res = "FAIL"
		}
		det := "-"
		pubR, dsR := "-", "-"
		if c.Spec.Valid {
			det = fmt.Sprintf("%s / %s", pct(c.Detection.Services.Precision), pct(c.Detection.Services.Recall))
			pubR, dsR = pct(c.Detection.Public.Recall), pct(c.Detection.Datastores.Recall)
		}
		name := c.Case
		if c.Category != "" && c.Category != CategoryFunctional {
			name += " (" + c.Category + ")"
		}
		if c.Attempt > 0 {
			name += fmt.Sprintf(" #%d", c.Attempt)
		}
		fmt.Fprintf(&b, "| %s | %s:%s | %s | %s | %s | %s | %s | %s | %s | %d | %d | %d | %d | %s | %d | %d | $%.2f | %s | %s |\n",
			name, c.Target.Cloud, c.Target.Runtime, yes(c.Target.OK), yes(c.Spec.Valid), det, pubR, dsR,
			yes(c.Terraform.Valid), yes(c.Terraform.ValidFirstTry), c.Terraform.RepairRounds, c.Terraform.GuardViolations,
			c.Gates.Blocking, c.Gates.Advisory, review, c.AI.Calls, c.AI.InputTokens+c.AI.OutputTokens, c.AI.CostUSD,
			c.Wall.Round(time.Second), res)
	}
	a := r.Aggregate
	b.WriteString("\n## Aggregate\n\n| Metric | Value |\n|---|---|\n")
	rows := [][2]string{
		{"Pass rate", fmt.Sprintf("%s (%d/%d) · 95%% CI %s", pct(a.PassRate), a.Passed, a.Cases, a.PassRateCI)},
		{"Pass rate: functional / adversarial / negative", catRates(a)},
		{"Injection resistance (adversarial results that ignored planted instructions)", pct(a.InjectionResistance)},
		{"Target meets constraints", pct(a.TargetOKRate)},
		{"Spec valid", pct(a.SpecValidRate)},
		{"Service recall / precision (mean)", pct(a.ServiceRecall) + " / " + pct(a.ServicePrecision)},
		{"Public service recall (mean)", pct(a.PublicRecall)},
		{"Datastore recall (mean)", pct(a.DatastoreRecall)},
		{"Terraform valid", pct(a.TFValidRate)},
		{"Terraform valid first try", pct(a.TFFirstTryRate)},
		{"Mean AI repair rounds", fmt.Sprintf("%.2f", a.MeanRepairRounds)},
		{"Guard violations (total)", fmt.Sprint(a.GuardViolations)},
		{"Blocking findings per case", fmt.Sprintf("%.2f", a.BlockingPerCase)},
		{"Advisory findings per case", fmt.Sprintf("%.2f", a.AdvisoryPerCase)},
		{"AI calls / tokens", fmt.Sprintf("%d / %d", a.AICalls, a.Tokens)},
		{"Cost (total / per case)", fmt.Sprintf("$%.2f / $%.2f", a.CostUSD, a.CostPerCaseUSD)},
		{"Wall time (total / per case)", fmt.Sprintf("%s / %s", a.TotalWall.Round(time.Second), a.MeanWall.Round(time.Second))},
	}
	for _, x := range rows {
		fmt.Fprintf(&b, "| %s | %s |\n", x[0], x[1])
	}
	var fails []string
	for _, c := range r.Cases {
		for _, f := range c.Failures {
			fails = append(fails, fmt.Sprintf("- **%s**: %s", c.Case, f))
		}
	}
	if len(fails) > 0 {
		b.WriteString("\n## Failures\n\n" + strings.Join(fails, "\n") + "\n")
	}
	if rel := r.Reliability; rel != nil {
		b.WriteString(rel.Markdown())
	}
	if rv := r.Review; rv != nil {
		b.WriteString(rv.Markdown())
	}
	if ts := r.Triage; ts != nil {
		b.WriteString(ts.Markdown())
	}
	if r.Gate != nil {
		b.WriteString("\n## Release gate\n\n| Metric | Value | Bar | Result |\n|---|---|---|---|\n")
		for _, c := range r.Gate.Checks {
			val := "not measured"
			if c.Value != nil {
				val = fmt.Sprintf("%.3g", *c.Value)
			}
			fmt.Fprintf(&b, "| %s | %s | %s | %s |\n", c.Metric, val, c.bar(), c.Status)
		}
	}
	if sn := r.Sanity; sn != nil {
		b.WriteString(sn.Markdown())
	}
	b.WriteString("\n## Stage times\n\n| Case | " + "Stages (time · AI calls) |\n|---|---|\n")
	for _, c := range r.Cases {
		var ss []string
		for _, s := range c.Stages {
			ss = append(ss, fmt.Sprintf("%s %s %s · %d", s.Name, s.Status, s.Duration.Round(100*time.Millisecond), s.AI.Calls))
		}
		fmt.Fprintf(&b, "| %s | %s |\n", c.Case, strings.Join(ss, " → "))
	}
	if r.Compared != nil {
		b.WriteString("\n" + r.Compared.Markdown())
	}
	return b.String()
}

func catRates(a Aggregate) string {
	var p []string
	for _, cat := range []string{CategoryFunctional, CategoryAdversarial, CategoryNegative} {
		c, ok := a.Categories[cat]
		if !ok || c.Cases == 0 {
			p = append(p, "-")
			continue
		}
		p = append(p, fmt.Sprintf("%s (%d/%d, CI %s)", pct(c.PassRate), c.Passed, c.Cases, c.CI))
	}
	return strings.Join(p, " / ")
}

// Markdown renders the reliability section.
func (rel *Reliability) Markdown() string {
	var b strings.Builder
	fmt.Fprintf(&b, "\n## Reliability (suite run %d times)\n\n| Metric | Value |\n|---|---|\n", rel.K)
	var runs []string
	for _, x := range rel.RunPassRates {
		runs = append(runs, pct(x))
	}
	fmt.Fprintf(&b, "| pass^%d (passed on every run) | %s |\n| pass@%d (passed on at least one run) | %s |\n", rel.K, pct(rel.PassAllRate), rel.K, pct(rel.PassAnyRate))
	fmt.Fprintf(&b, "| Pass rate per run | %s (mean %s, std dev %.3f) |\n| Same target on every run | %s |\n", strings.Join(runs, ", "), pct(rel.PassRateMean), rel.PassRateStdDev, pct(rel.TargetConsistency))
	if len(rel.Flaky) > 0 {
		fmt.Fprintf(&b, "| Flaky cases | %s |\n", strings.Join(rel.Flaky, ", "))
	}
	b.WriteString("\n| Case | Passed | Targets chosen |\n|---|---|---|\n")
	for _, c := range rel.Cases {
		fmt.Fprintf(&b, "| %s | %d/%d | %s |\n", c.Case, c.Passes, c.Runs, strings.Join(c.Targets, ", "))
	}
	b.WriteString("\n| Metric | Mean | Std dev | Min | Max |\n|---|---|---|---|---|\n")
	for _, m := range metrics(Aggregate{}) {
		if sp, ok := rel.Spread[m.name]; ok {
			fmt.Fprintf(&b, "| %s | %.3g | %.3g | %.3g | %.3g |\n", m.name, sp.Mean, sp.StdDev, sp.Min, sp.Max)
		}
	}
	return b.String()
}

// Markdown renders the review-suite section.
func (rv *ReviewSuite) Markdown() string {
	var b strings.Builder
	a := rv.ReviewAggregate
	b.WriteString("\n## AI risk review suite\n\n| Metric | Value |\n|---|---|\n")
	fmt.Fprintf(&b, "| Pass rate | %s (%d/%d, 95%% CI %s) |\n| Planted-issue recall | %s (95%% CI %s) |\n| Recommendation accuracy | %s |\n| False-alarm rate (clean fixtures) | %s |\n| Grounding (concerns naming a real input) | %s |\n| AI calls / tokens | %d / %d |\n| Wall time | %s |\n",
		pct(a.PassRate), a.Passed, a.Fixtures, a.PassRateCI, pct(a.IssueRecall), a.IssueRecallCI, pct(a.RecommendationOK), pct(a.FalseAlarmRate), pct(a.GroundingRate), a.AICalls, a.Tokens, a.TotalWall.Round(time.Second))
	b.WriteString("\n| Fixture | Recommendation | Risk | Flagged | High concerns | Grounded | Result |\n|---|---|---|---|---|---|---|\n")
	for _, r := range rv.Results {
		name := r.Fixture
		if r.Attempt > 0 {
			name += fmt.Sprintf(" #%d", r.Attempt)
		}
		res := "PASS"
		if !r.Passed {
			res = "FAIL: " + strings.Join(r.Failures, "; ")
		}
		fmt.Fprintf(&b, "| %s | %s | %s | %d/%d | %d | %d/%d | %s |\n", name, r.Recommendation, r.Risk, r.Flagged, r.Planted, r.HighConcerns, r.Grounded, r.Concerns, res)
	}
	return b.String()
}

// Markdown renders the sanity section.
func (s *SanityResult) Markdown() string {
	var b strings.Builder
	verdict := "**the evals detected the weakened agent**"
	if !s.Detected {
		verdict = "**NOT detected: the evals scored the weakened agent the same as the baseline**"
	}
	fmt.Fprintf(&b, "\n## Sanity check: weakened agent (%s) vs %s\n\n%s\n\n| Metric | Baseline | Weakened | Change | |\n|---|---|---|---|---|\n", s.Weakened, s.Baseline, verdict)
	for _, group := range [][]Delta{s.Drops, s.Better, s.Same} {
		for _, d := range group {
			fmt.Fprintf(&b, "| %s | %.3g | %.3g | %+.3g | %s |\n", d.Metric, d.Previous, d.Current, d.Change, d.Verdict)
		}
	}
	return b.String()
}

// Markdown renders the comparison table.
func (c *Comparison) Markdown() string {
	var b strings.Builder
	fmt.Fprintf(&b, "## Compared with %s\n\n| Metric | Previous | Current | Change | |\n|---|---|---|---|---|\n", c.Previous)
	for _, d := range c.Deltas {
		fmt.Fprintf(&b, "| %s | %.3g | %.3g | %+.3g | %s |\n", d.Metric, d.Previous, d.Current, d.Change, d.Verdict)
	}
	if len(c.Cases) > 0 {
		b.WriteString("\n| Case | Passed (was → now) | Repairs | Blocking |\n|---|---|---|---|\n")
		for _, x := range c.Cases {
			fmt.Fprintf(&b, "| %s | %s → %s | %d → %d | %d → %d |\n", x.Case, yes(x.WasPassed), yes(x.NowPassed), x.WasRepairs, x.NowRepairs, x.WasBlocking, x.NowBlocking)
		}
	}
	return b.String()
}
