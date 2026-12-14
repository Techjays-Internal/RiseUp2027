package guardrails

import (
	"path/filepath"
	"slices"
	"strconv"
	"testing"

	"infra-pilot/internal/runbook"
)

// FuzzCheckResolvedBounds: whatever parameter values the AI proposes for a runbook of the
// shipped catalogue, a proposal that passes both the runbook policy and the guardrails only ever
// passes values inside the guardrail bounds and allowlists to its actions (count=9 is refused).
func FuzzCheckResolvedBounds(f *testing.F) {
	cat, err := runbook.Load(filepath.Join("..", "..", "runbooks"))
	if err != nil {
		f.Fatal(err)
	}
	g := Default()
	for i := range cat.Runbooks {
		for _, v := range []string{"2", "9", "0", "-1", "4", "+3", "03", " 4 ", "4096", "4097", "1e3", "99999999999999999999", "hosted", "local", "$count", ""} {
			f.Add(uint8(i), "api", v, v)
		}
	}
	f.Add(uint8(0), "../api", "2", "2")
	f.Fuzz(func(t *testing.T, idx uint8, service, a, b string) {
		rb := cat.Runbooks[int(idx)%len(cat.Runbooks)]
		app := runbook.App{Name: "shop", Cloud: rb.Clouds[0], Environment: "dev", Services: map[string]string{service: rb.Runtimes[0]}}
		p := runbook.Proposal{RunbookID: rb.ID, Params: map[string]string{}}
		vals := []string{a, b}
		for _, prm := range rb.Params {
			if prm.Type == runbook.TypeService {
				p.Params[prm.Name] = service
				continue
			}
			p.Params[prm.Name] = vals[0]
			vals = append(vals[1:], vals[0])
		}
		res, err := cat.Check(app, p)
		if err != nil {
			return
		}
		if err := g.CheckResolved("shop", res); err != nil {
			return
		}
		for _, s := range rb.Steps {
			act, ok := g.Actions[s.Action]
			if !ok {
				t.Fatalf("%s: action %s accepted outside the allowlist", rb.ID, s.Action)
			}
			for arg := range s.With {
				v := res.Arg(s, arg)
				if bd, ok := act.Bounds[arg]; ok {
					n, err := strconv.Atoi(v)
					if err != nil || n < bd.Min || n > bd.Max {
						t.Fatalf("%s: %s.%s=%q accepted outside %d..%d (proposal %v)", rb.ID, s.Action, arg, v, bd.Min, bd.Max, p.Params)
					}
				}
				if allowed, ok := act.Enums[arg]; ok && !slices.Contains(allowed, v) {
					t.Fatalf("%s: %s.%s=%q accepted outside the allowlist %v", rb.ID, s.Action, arg, v, allowed)
				}
			}
		}
	})
}

func TestScaleCountNineRefused(t *testing.T) {
	cat, err := runbook.Load(filepath.Join("..", "..", "runbooks"))
	if err != nil {
		t.Fatal(err)
	}
	app := runbook.App{Name: "shop", Cloud: "aws", Environment: "dev", Services: map[string]string{"api": "serverless-container"}}
	if _, err := cat.Check(app, runbook.Proposal{RunbookID: "ecs-scale-service", Params: map[string]string{"service": "api", "count": "9"}}); err == nil {
		t.Fatal("count=9 accepted by the runbook policy")
	}
	// A runbook whose own limit was widened to 9 still cannot pass count=9: the guardrail bound is 1..4.
	wide := *cat.Get("ecs-scale-service")
	wide.Params = slices.Clone(wide.Params)
	nine := 9
	wide.Params[slices.IndexFunc(wide.Params, func(p runbook.Param) bool { return p.Name == "count" })].Max = &nine
	wcat := &runbook.Catalogue{Runbooks: []*runbook.Runbook{&wide}}
	res, err := wcat.Check(app, runbook.Proposal{RunbookID: "ecs-scale-service", Params: map[string]string{"service": "api", "count": "9"}})
	if err != nil {
		t.Fatal(err)
	}
	g := Default()
	if err := g.CheckResolved("shop", res); err == nil {
		t.Fatal("count=9 passed the guardrails")
	}
}
