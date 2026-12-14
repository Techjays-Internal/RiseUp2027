package runbook

import (
	"context"
	"strings"
	"testing"

	"infra-pilot/internal/execx"
)

func TestEveryActionHasAPreview(t *testing.T) {
	for _, n := range ActionNames() {
		if _, ok := previews[n]; !ok {
			t.Errorf("action %s has no dry-run preview", n)
		}
	}
	for n := range previews {
		if _, ok := actions[n]; !ok {
			t.Errorf("preview for unknown action %s", n)
		}
	}
}

// A dry run of every shipped runbook prints its commands and never runs one.
func TestPreviewNeverExecutes(t *testing.T) {
	c, err := Load("../../runbooks")
	if err != nil {
		t.Fatal(err)
	}
	ex := &Exec{Region: "us-east-1", Cluster: "demo", App: "demo", Kubeconfig: "/tmp/kc",
		Run: func(context.Context, execx.Cmd) (execx.Result, error) {
			t.Fatal("preview must not run a command")
			return execx.Result{}, nil
		}}
	for _, r := range c.Runbooks {
		res, err := r.SampleResolved("", nil)
		if err != nil {
			t.Fatalf("%s: %v", r.ID, err)
		}
		steps, err := Preview(ex, res)
		if err != nil || len(steps) != len(r.Steps) {
			t.Fatalf("%s: %v", r.ID, err)
		}
		changes := 0
		for _, s := range steps {
			for _, cmd := range s.Commands {
				if cmd.Change {
					changes++
				}
				if !strings.HasPrefix(cmd.Line, "aws ") && !strings.HasPrefix(cmd.Line, "kubectl ") {
					t.Errorf("%s: unexpected command %q", r.ID, cmd.Line)
				}
			}
		}
		if changes == 0 {
			t.Errorf("%s: a dry run must show the changing command", r.ID)
		}
		if out := FormatPreview(res, steps); !strings.Contains(out, "DRY RUN") || !strings.Contains(out, "change $") {
			t.Errorf("%s: %s", r.ID, out)
		}
	}
}

func TestPreviewShowsResolvedValues(t *testing.T) {
	c, err := Load("../../runbooks")
	if err != nil {
		t.Fatal(err)
	}
	res, err := c.Get("k8s-scale-deployment").SampleResolved("api", map[string]string{"replicas": "3"})
	if err != nil {
		t.Fatal(err)
	}
	steps, _ := Preview(&Exec{Kubeconfig: "/tmp/kc"}, res)
	if got := steps[0].Commands[1].Line; got != "kubectl --kubeconfig /tmp/kc scale deployment/api --replicas=3" {
		t.Fatalf("preview command %q", got)
	}
	if _, err := c.Get("k8s-scale-deployment").SampleResolved("api", map[string]string{"replicas": "9"}); err == nil {
		t.Fatal("out-of-limit value must be refused in a preview too")
	}
	if _, err := c.Get("llm-scale-gateway").SampleResolved("billing", nil); err == nil {
		t.Fatal("service outside the runbook's name pattern must be refused")
	}
	if _, err := c.Get("ecs-scale-service").SampleResolved("api", map[string]string{"nope": "1"}); err == nil {
		t.Fatal("unknown parameter must be refused")
	}
}

func TestRollbackSchema(t *testing.T) {
	base := `id: x
title: t
description: d
clouds: [aws]
runtimes: [serverless-container]
environments: [dev]
risk: safe
params:
  - {name: service, type: service, required: true, description: s}
steps:
  - action: ecs.force_new_deployment
`
	for name, rb := range map[string]string{
		"both":      "rollback: {runbook: y, none: true, reason: r}\n",
		"neither":   "rollback: {reason: r}\n",
		"no reason": "rollback: {none: true}\n",
		"typo":      "rollback: {none: true, reason: r, runbok: y}\n",
	} {
		if _, err := Parse([]byte(base + rb)); err == nil {
			t.Errorf("%s: accepted", name)
		}
	}
	if _, err := Parse([]byte(base + "rollback: {none: true, reason: a restart has nothing to undo}\n")); err != nil {
		t.Fatal(err)
	}
}
