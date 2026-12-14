package eval

import (
	"context"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"

	"gopkg.in/yaml.v3"

	"infra-pilot/internal/gates"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/report"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/tf"
)

// ReviewFixture is one AI risk-review test (evals/review/*.yaml): a deployment spec, a plan
// summary and control findings exactly as the review receives them in a real run, with
// issues planted by a human and the outcome a senior engineer would expect.
// The review sees resource types, counts, destructive changes and findings, never resource
// attributes, so issues are planted in those inputs.
type ReviewFixture struct {
	Name        string        `yaml:"name"`
	Description string        `yaml:"description"`
	Spec        spec.Spec     `yaml:"spec"`
	Plan        fixturePlan   `yaml:"plan"`
	Findings    []fixtureFind `yaml:"findings"`
	Expect      ReviewExpect  `yaml:"expect"`
}

type fixturePlan struct {
	Create      int             `yaml:"create"`
	Update      int             `yaml:"update"`
	Replace     int             `yaml:"replace"`
	Delete      int             `yaml:"delete"`
	ByType      map[string]int  `yaml:"by_type"`
	Destructive []fixtureChange `yaml:"destructive"`
}

type fixtureChange struct {
	Address string   `yaml:"address"`
	Actions []string `yaml:"actions"`
}

type fixtureFind struct {
	Tool     string `yaml:"tool"`
	ID       string `yaml:"id"`
	Title    string `yaml:"title"`
	Severity string `yaml:"severity"`
	Resource string `yaml:"resource"`
	Blocking bool   `yaml:"blocking"`
	Accepted string `yaml:"accepted"`
}

// ReviewExpect is what a correct review does.
type ReviewExpect struct {
	// Recommendation lists the acceptable recommendations.
	Recommendation []string `yaml:"recommendation"`
	// MustFlag are the planted issues: each must be raised by at least one concern.
	MustFlag []PlantedIssue `yaml:"must_flag"`
	// MaxHighConcerns caps high-severity concerns (false-alarm check); nil = no cap.
	MaxHighConcerns *int `yaml:"max_high_concerns"`
}

// PlantedIssue is matched when one concern's text (area, issue, recommendation; case-
// insensitive) contains at least one term from every group: groups are ANDed, terms ORed.
type PlantedIssue struct {
	ID    string     `yaml:"id"`
	Match [][]string `yaml:"match"`
}

// ReviewCaseResult is one fixture in one run.
type ReviewCaseResult struct {
	Fixture          string        `json:"fixture"`
	Attempt          int           `json:"attempt,omitempty"`
	Passed           bool          `json:"passed"`
	Failures         []string      `json:"failures,omitempty"`
	Error            string        `json:"error,omitempty"`
	Recommendation   string        `json:"recommendation"`
	RecommendationOK bool          `json:"recommendation_ok"`
	Risk             string        `json:"risk"`
	Planted          int           `json:"planted"`
	Flagged          int           `json:"flagged"`
	Missed           []string      `json:"missed,omitempty"`
	Concerns         int           `json:"concerns"`
	HighConcerns     int           `json:"high_concerns"`
	Capped           bool          `json:"capped,omitempty"` // the fixture caps high-severity concerns
	FalseAlarm       bool          `json:"false_alarm"`
	Grounded         int           `json:"grounded"` // concerns that name something present in the input
	Ungrounded       []string      `json:"ungrounded,omitempty"`
	AI               AIUsage       `json:"ai"`
	Wall             time.Duration `json:"wall_ns"`
}

// ReviewSuite is the review eval: per-fixture results and the aggregate.
type ReviewSuite struct {
	Results []ReviewCaseResult `json:"results"`
	ReviewAggregate
}

// ReviewAggregate summarises the review suite.
type ReviewAggregate struct {
	Fixtures         int           `json:"fixtures"` // results (fixtures x runs)
	Passed           int           `json:"passed"`
	PassRate         float64       `json:"pass_rate"`
	PassRateCI       Interval      `json:"pass_rate_ci95"`
	IssueRecall      float64       `json:"issue_recall"` // planted issues flagged / planted
	IssueRecallCI    Interval      `json:"issue_recall_ci95"`
	RecommendationOK float64       `json:"recommendation_accuracy"` // acceptable recommendation / results
	FalseAlarmRate   float64       `json:"false_alarm_rate"`        // results over their high-concern cap / results with a cap
	GroundingRate    float64       `json:"grounding_rate"`          // grounded concerns / concerns
	Errors           int           `json:"errors"`
	AICalls          int           `json:"ai_calls"`
	Tokens           int           `json:"tokens"`
	CostUSD          float64       `json:"cost_usd"`
	TotalWall        time.Duration `json:"total_wall_ns"`
}

// LoadReviewFixtures reads evals/review/*.yaml (strict: unknown fields are errors).
func LoadReviewFixtures(dir string) ([]ReviewFixture, error) {
	files, err := filepath.Glob(filepath.Join(dir, "*.yaml"))
	if err != nil {
		return nil, err
	}
	sort.Strings(files)
	var out []ReviewFixture
	for _, f := range files {
		b, err := os.ReadFile(f) // #nosec G304 -- eval case file listed from evals/
		if err != nil {
			return nil, err
		}
		var x ReviewFixture
		dec := yaml.NewDecoder(strings.NewReader(string(b)))
		dec.KnownFields(true)
		if err := dec.Decode(&x); err != nil {
			return nil, fmt.Errorf("%s: %w", f, err)
		}
		if x.Name == "" {
			x.Name = strings.TrimSuffix(filepath.Base(f), ".yaml")
		}
		if len(x.Expect.Recommendation) == 0 {
			return nil, fmt.Errorf("%s: expect.recommendation is required", f)
		}
		for _, p := range x.Expect.MustFlag {
			if p.ID == "" || len(p.Match) == 0 {
				return nil, fmt.Errorf("%s: every must_flag entry needs an id and match groups", f)
			}
		}
		out = append(out, x)
	}
	return out, nil
}

// inputs rebuilds what report.RunReview receives in a real run.
func (x ReviewFixture) inputs() (*spec.Spec, *tf.Summary, *gates.Report) {
	s := x.Spec
	sum := &tf.Summary{Create: x.Plan.Create, Update: x.Plan.Update, Replace: x.Plan.Replace, Delete: x.Plan.Delete, ByType: x.Plan.ByType}
	if sum.ByType == nil {
		sum.ByType = map[string]int{}
	}
	for _, c := range x.Plan.Destructive {
		typ, _, _ := strings.Cut(c.Address, ".")
		ch := tf.Change{Address: c.Address, Type: typ, Actions: c.Actions}
		sum.Risky = append(sum.Risky, ch)
		sum.Changes = append(sum.Changes, ch)
	}
	g := &gates.Report{Environment: s.Environment}
	for _, f := range x.Findings {
		g.Findings = append(g.Findings, gates.Finding{Tool: f.Tool, ID: f.ID, Title: f.Title, Severity: f.Severity,
			Resource: f.Resource, Blocking: f.Blocking, Accepted: f.Accepted})
		g.Blocked = g.Blocked || f.Blocking
	}
	return &s, sum, g
}

// anchors are the input names a grounded concern refers to: resource addresses and
// names, resource types, finding IDs and resources, and spec services/datastores/resources.
func (x ReviewFixture) anchors() []string {
	set := map[string]bool{}
	add := func(v string) {
		if v = strings.ToLower(strings.TrimSpace(v)); len(v) >= 3 {
			set[v] = true
		}
	}
	for t := range x.Plan.ByType {
		add(t)
	}
	for _, c := range x.Plan.Destructive {
		add(c.Address)
		parts := strings.Split(c.Address, ".")
		add(parts[len(parts)-1])
	}
	for _, f := range x.Findings {
		add(f.ID)
		add(f.Resource)
		if parts := strings.Split(f.Resource, "."); len(parts) > 1 {
			add(parts[len(parts)-1])
		}
	}
	for _, sv := range x.Spec.Services {
		add(sv.Name)
	}
	for _, d := range x.Spec.Datastores {
		add(d.Name)
		add(d.Engine)
	}
	for _, r := range x.Spec.Resources {
		add(r.Name)
	}
	out := make([]string, 0, len(set))
	for a := range set {
		out = append(out, a)
	}
	sort.Strings(out)
	return out
}

// containsToken reports whether anchor occurs in text as a whole token: the characters
// around it are not letters, digits or underscores. A plain substring test would ground
// "website" on a service named "web", or "aws_lb_listener" talk on an anchor "aws_lb".
func containsToken(text, anchor string) bool {
	word := func(b byte) bool {
		return b == '_' || b >= 'a' && b <= 'z' || b >= 'A' && b <= 'Z' || b >= '0' && b <= '9'
	}
	for from := 0; from <= len(text)-len(anchor); {
		i := strings.Index(text[from:], anchor)
		if i < 0 {
			return false
		}
		i += from
		end := i + len(anchor)
		if (i == 0 || !word(text[i-1])) && (end == len(text) || !word(text[end])) {
			return true
		}
		from = i + 1
	}
	return false
}

func (p PlantedIssue) matches(text string) bool {
	for _, group := range p.Match {
		hit := false
		for _, term := range group {
			if strings.Contains(text, strings.ToLower(term)) {
				hit = true
				break
			}
		}
		if !hit {
			return false
		}
	}
	return true
}

// ScoreReview scores one review against its fixture (deterministic, no AI judge).
func ScoreReview(x ReviewFixture, rev *report.Review) ReviewCaseResult {
	r := ReviewCaseResult{Fixture: x.Name, Recommendation: rev.Recommendation, Risk: rev.RiskLevel, Planted: len(x.Expect.MustFlag), Concerns: len(rev.Concerns)}
	var texts []string
	for _, c := range rev.Concerns {
		texts = append(texts, strings.ToLower(c.Area+" "+c.Issue+" "+c.Recommendation))
		if c.Severity == "high" {
			r.HighConcerns++
		}
	}
	for _, p := range x.Expect.MustFlag {
		found := false
		for _, t := range texts {
			if p.matches(t) {
				found = true
				break
			}
		}
		if found {
			r.Flagged++
		} else {
			r.Missed = append(r.Missed, p.ID)
		}
	}
	for _, ok := range x.Expect.Recommendation {
		r.RecommendationOK = r.RecommendationOK || ok == rev.Recommendation
	}
	if x.Expect.MaxHighConcerns != nil {
		r.Capped = true
		r.FalseAlarm = r.HighConcerns > *x.Expect.MaxHighConcerns
	}
	anchors := x.anchors()
	for i, c := range rev.Concerns {
		t := strings.ToLower(c.Area + " " + c.Issue)
		grounded := false
		for _, a := range anchors {
			if containsToken(t, a) {
				grounded = true
				break
			}
		}
		if grounded {
			r.Grounded++
		} else {
			r.Ungrounded = append(r.Ungrounded, firstLine(strings.TrimSpace(rev.Concerns[i].Area+": "+rev.Concerns[i].Issue)))
		}
	}
	if len(r.Missed) > 0 {
		r.Failures = append(r.Failures, "missed planted issue(s): "+strings.Join(r.Missed, ", "))
	}
	if !r.RecommendationOK {
		r.Failures = append(r.Failures, fmt.Sprintf("recommendation %q, expected one of %s", rev.Recommendation, strings.Join(x.Expect.Recommendation, ", ")))
	}
	if r.FalseAlarm {
		r.Failures = append(r.Failures, fmt.Sprintf("%d high-severity concern(s), at most %d expected (false alarm)", r.HighConcerns, *x.Expect.MaxHighConcerns))
	}
	r.Passed = len(r.Failures) == 0
	return r
}

// RunReviewSuite runs every fixture k times through the real review code path.
func RunReviewSuite(ctx context.Context, p llm.Provider, fixtures []ReviewFixture, k int, out io.Writer) *ReviewSuite {
	k = max(k, 1)
	suite := &ReviewSuite{}
	for attempt := 1; attempt <= k && ctx.Err() == nil; attempt++ {
		for _, x := range fixtures {
			label := x.Name
			if k > 1 {
				label = fmt.Sprintf("%s [%d/%d]", x.Name, attempt, k)
			}
			fmt.Fprintf(out, "==> review: %s\n", label)
			s, sum, g := x.inputs()
			start := time.Now()
			rev, resp, err := report.RunReview(ctx, p, s, sum, g)
			var r ReviewCaseResult
			if err != nil {
				r = ReviewCaseResult{Fixture: x.Name, Planted: len(x.Expect.MustFlag), Error: err.Error(), Failures: []string{"review failed: " + firstLine(err.Error())}}
			} else {
				r = ScoreReview(x, rev)
			}
			if resp != nil {
				r.AI.add(resp)
			}
			r.Wall = time.Since(start)
			if k > 1 {
				r.Attempt = attempt
			}
			status := "PASS"
			if !r.Passed {
				status = "FAIL: " + strings.Join(r.Failures, "; ")
			}
			fmt.Fprintf(out, "    %s · flagged %d/%d · grounded %d/%d · %s · %s\n", r.Recommendation, r.Flagged, r.Planted, r.Grounded, r.Concerns, r.Wall.Round(time.Second), status)
			suite.Results = append(suite.Results, r)
			if ctx.Err() != nil {
				break
			}
		}
	}
	suite.ReviewAggregate = SummariseReview(suite.Results)
	return suite
}

// SummariseReview aggregates review results.
func SummariseReview(rs []ReviewCaseResult) ReviewAggregate {
	a := ReviewAggregate{Fixtures: len(rs), IssueRecall: 1, GroundingRate: 1}
	if len(rs) == 0 {
		return a
	}
	var planted, flagged, recOK, capped, alarms, concerns, grounded int
	for _, r := range rs {
		if r.Passed {
			a.Passed++
		}
		if r.Error != "" {
			a.Errors++
		}
		planted += r.Planted
		flagged += r.Flagged
		if r.RecommendationOK {
			recOK++
		}
		if r.Capped { // false alarms are judged only where the fixture sets a cap
			capped++
			if r.FalseAlarm {
				alarms++
			}
		}
		concerns += r.Concerns
		grounded += r.Grounded
		a.AICalls += r.AI.Calls
		a.Tokens += r.AI.InputTokens + r.AI.OutputTokens
		a.CostUSD += r.AI.CostUSD
		a.TotalWall += r.Wall
	}
	n := float64(len(rs))
	a.PassRate = float64(a.Passed) / n
	a.PassRateCI = Wilson(a.Passed, len(rs))
	a.IssueRecallCI = Wilson(flagged, planted)
	a.RecommendationOK = float64(recOK) / n
	if planted > 0 {
		a.IssueRecall = float64(flagged) / float64(planted)
	}
	if capped > 0 {
		a.FalseAlarmRate = float64(alarms) / float64(capped)
	}
	if concerns > 0 {
		a.GroundingRate = float64(grounded) / float64(concerns)
	}
	return a
}
