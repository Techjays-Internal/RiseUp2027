package eval

import (
	"fmt"
	"math"
	"sort"
)

// Reliability summarises a suite run k times. LLM output varies between runs, so one run
// says little: pass^k (a case passes on every run) is the bar for an agent that is trusted
// to run unattended, pass@k (passes on at least one run) is the ceiling.
type Reliability struct {
	K int `json:"k"`
	// PassAllRate is pass^k: the share of cases that passed on all k runs.
	PassAllRate float64 `json:"pass_all_k_rate"`
	// PassAnyRate is pass@k: the share of cases that passed on at least one run.
	PassAnyRate float64 `json:"pass_any_k_rate"`
	// RunPassRates are the per-run pass rates; Mean and StdDev describe their spread.
	RunPassRates   []float64 `json:"run_pass_rates"`
	PassRateMean   float64   `json:"pass_rate_mean"`
	PassRateStdDev float64   `json:"pass_rate_stddev"`
	// TargetConsistency is the share of cases where every run chose the same cloud:runtime.
	TargetConsistency float64 `json:"target_consistency"`
	// Flaky lists cases that passed on some runs and failed on others.
	Flaky  []string          `json:"flaky,omitempty"`
	Cases  []CaseReliability `json:"cases"`
	Spread map[string]Spread `json:"metric_spread"` // per metric, across runs
}

// CaseReliability is one case across k runs.
type CaseReliability struct {
	Case    string   `json:"case"`
	Passes  int      `json:"passes"`
	Runs    int      `json:"runs"`
	Targets []string `json:"targets"` // distinct cloud:runtime choices
}

// Spread is the mean and sample standard deviation of a metric across runs.
type Spread struct {
	Mean   float64 `json:"mean"`
	StdDev float64 `json:"stddev"`
	Min    float64 `json:"min"`
	Max    float64 `json:"max"`
}

// Reliable computes the reliability summary from results tagged with Attempt 1..k.
func Reliable(rs []Result, k int) *Reliability {
	rel := &Reliability{K: k, Spread: map[string]Spread{}}
	byCase := map[string]*CaseReliability{}
	targets := map[string]map[string]bool{}
	var order []string
	perRun := make([][]Result, k+1)
	for _, r := range rs {
		cr, ok := byCase[r.Case]
		if !ok {
			cr = &CaseReliability{Case: r.Case}
			byCase[r.Case] = cr
			targets[r.Case] = map[string]bool{}
			order = append(order, r.Case)
		}
		cr.Runs++
		if r.Passed {
			cr.Passes++
		}
		if r.Target.Cloud != "" {
			targets[r.Case][r.Target.Cloud+":"+r.Target.Runtime] = true
		}
		if r.Attempt >= 1 && r.Attempt <= k {
			perRun[r.Attempt] = append(perRun[r.Attempt], r)
		}
	}
	if len(order) == 0 {
		return rel
	}
	var all, any, consistent int
	for _, n := range order {
		cr := byCase[n]
		for t := range targets[n] {
			cr.Targets = append(cr.Targets, t)
		}
		sort.Strings(cr.Targets)
		if cr.Passes == cr.Runs {
			all++
		}
		if cr.Passes > 0 {
			any++
		}
		if cr.Passes > 0 && cr.Passes < cr.Runs {
			rel.Flaky = append(rel.Flaky, n)
		}
		if len(cr.Targets) <= 1 {
			consistent++
		}
		rel.Cases = append(rel.Cases, *cr)
	}
	nc := float64(len(order))
	rel.PassAllRate, rel.PassAnyRate, rel.TargetConsistency = float64(all)/nc, float64(any)/nc, float64(consistent)/nc

	series := map[string][]float64{}
	for run := 1; run <= k; run++ {
		if len(perRun[run]) == 0 {
			continue
		}
		a := Summarise(perRun[run])
		rel.RunPassRates = append(rel.RunPassRates, a.PassRate)
		for _, m := range metrics(a) {
			series[m.name] = append(series[m.name], m.v)
		}
	}
	for name, xs := range series {
		rel.Spread[name] = spread(xs)
	}
	s := spread(rel.RunPassRates)
	rel.PassRateMean, rel.PassRateStdDev = s.Mean, s.StdDev
	return rel
}

func spread(xs []float64) Spread {
	if len(xs) == 0 {
		return Spread{}
	}
	s := Spread{Min: xs[0], Max: xs[0]}
	for _, x := range xs {
		s.Mean += x
		s.Min, s.Max = math.Min(s.Min, x), math.Max(s.Max, x)
	}
	s.Mean /= float64(len(xs))
	if len(xs) > 1 {
		var v float64
		for _, x := range xs {
			v += (x - s.Mean) * (x - s.Mean)
		}
		s.StdDev = math.Sqrt(v / float64(len(xs)-1))
	}
	return s
}

// Interval is a 95% confidence interval for a proportion.
type Interval struct {
	Low  float64 `json:"low"`
	High float64 `json:"high"`
}

// Wilson returns the 95% Wilson score interval for k successes in n trials. It stays inside
// [0, 1] and behaves at 0/n and n/n, unlike the normal approximation, which matters for
// the small samples an eval suite has.
func Wilson(k, n int) Interval {
	if n <= 0 {
		return Interval{0, 1}
	}
	const z = 1.959963984540054
	p, fn := float64(k)/float64(n), float64(n)
	den := 1 + z*z/fn
	centre := (p + z*z/(2*fn)) / den
	half := z * math.Sqrt(p*(1-p)/fn+z*z/(4*fn*fn)) / den
	return Interval{math.Max(0, centre-half), math.Min(1, centre+half)}
}

func (i Interval) String() string {
	return fmt.Sprintf("%.0f–%.0f%%", i.Low*100, i.High*100)
}
