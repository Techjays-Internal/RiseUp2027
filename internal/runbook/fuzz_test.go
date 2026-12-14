package runbook

import (
	"os"
	"path/filepath"
	"testing"
)

// FuzzParseValidate: any runbook file, however malformed, is decoded and validated without a
// panic; a runbook that validates can be checked against a proposal (any parameter value) and
// rendered without a panic, and every int it resolves is inside the parameter's limits.
func FuzzParseValidate(f *testing.F) {
	files, _ := filepath.Glob(filepath.Join("..", "..", "runbooks", "*.yaml"))
	for _, p := range files {
		if b, err := os.ReadFile(p); err == nil { // #nosec G304 -- test seeds from the repository
			f.Add(b, "3")
		}
	}
	for _, s := range []string{
		"",
		"id: x\n",
		"id: a\ntitle: t\nclouds: [aws]\nruntimes: [serverless-container]\nenvironments: [dev]\nrisk: safe\nparams: [{name: service, type: service, required: true, description: d}]\nsteps: [{action: ecs.force_new_deployment}]\n",
		"params: [{name: n, type: int, min: 5, max: 1, description: d}]\n",
		"params: [{name: n, type: int, description: d}]\nsteps: [{action: ecs.set_desired_count, with: {count: $n}}]\n",
		"params: [{name: s, type: string, pattern: \"(\", description: d}]\n",
		"params: [{name: service, type: service, pattern: \"[\", required: true, description: d}]\n",
		"steps: [{action: nope, with: {x: $missing}}]\nrollback: {none: true}\n",
		"maximum: 3\n",
	} {
		f.Add([]byte(s), "9")
	}
	f.Fuzz(func(t *testing.T, b []byte, val string) {
		rb, err := Parse(b)
		if err != nil {
			return
		}
		app := App{Name: "shop", Environment: "dev", Services: map[string]string{}}
		if len(rb.Clouds) > 0 {
			app.Cloud = rb.Clouds[0]
		}
		if len(rb.Environments) > 0 {
			app.Environment = rb.Environments[0]
		}
		p := Proposal{RunbookID: rb.ID, Params: map[string]string{}}
		for _, prm := range rb.Params {
			p.Params[prm.Name] = val
			_ = prm.Limits()
		}
		for _, rt := range rb.Runtimes {
			app.Services[val] = rt
		}
		cat := &Catalogue{Runbooks: []*Runbook{rb}}
		_ = cat.Eligible(app)
		_ = rb.Services(app)
		res, err := cat.Check(app, p)
		if err != nil {
			return
		}
		_ = res.ParamsText()
		for name, n := range res.Ints {
			if prm := rb.Param(name); prm == nil || n < *prm.Min || n > *prm.Max {
				t.Fatalf("param %s resolved to %d outside its limits", name, n)
			}
		}
		for _, s := range rb.Steps {
			for arg := range s.With {
				_ = res.Arg(s, arg)
			}
		}
	})
}
