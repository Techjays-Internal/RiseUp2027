package runbook

import (
	"fmt"
	"strconv"
	"strings"

	"infra-pilot/internal/execx"
)

// Dry run / preview. Preview renders the exact commands each step of a resolved runbook runs,
// in order, WITHOUT running anything (no Runner is called, no cloud is reached). Values that only
// exist at run time (the current task definition revision, the function name the lookup finds)
// are shown as <placeholders>; every value that comes from the runbook or its parameters is
// shown as it will be passed. The commands mirror actions.go exactly; previewTest keeps every
// built-in action covered.

// PreviewCommand is one command of a step: Change is false for the read-only lookups a step
// does first (Prepare also runs those), true for the command that changes the deployment;
// false for waits too (they only poll).
type PreviewCommand struct {
	Change bool   `json:"change"`
	Line   string `json:"command"`
}

// PreviewStep is one runbook step in a dry run.
type PreviewStep struct {
	Action   string           `json:"action"`
	Summary  string           `json:"summary"`
	Wait     bool             `json:"wait,omitempty"`
	Commands []PreviewCommand `json:"commands"`
}

// previewCtx renders commands the way Exec runs them.
type previewCtx struct {
	e   *Exec
	svc string
	arg func(string) string
}

func orPH(v, ph string) string {
	if strings.TrimSpace(v) == "" {
		return ph
	}
	return v
}

func (p previewCtx) aws(change bool, args ...string) PreviewCommand {
	args = execx.AWSCmd{Region: orPH(p.e.Region, "<region>"), JSON: true}.Args(args...) // as Exec.aws runs it
	return PreviewCommand{Change: change, Line: "aws " + strings.Join(quoteArgs(args), " ")}
}

func (p previewCtx) kubectl(change bool, args ...string) PreviewCommand {
	args = append([]string{"--kubeconfig", orPH(p.e.Kubeconfig, "<kubeconfig>")}, args...)
	return PreviewCommand{Change: change, Line: "kubectl " + strings.Join(quoteArgs(args), " ")}
}

func (p previewCtx) cluster() string { return orPH(p.e.Cluster, "<cluster>") }

func (p previewCtx) describeService() PreviewCommand {
	return p.aws(false, "ecs", "describe-services", "--cluster", p.cluster(), "--services", p.svc)
}

func (p previewCtx) lambdaLookup() PreviewCommand {
	name := p.svc
	if p.e.App != "" {
		name = p.e.App + "-" + p.svc
	}
	c := p.aws(false, "lambda", "get-function-configuration", "--function-name", name)
	c.Line += "   # falls back to --function-name " + p.svc
	return c
}

const fnPH = "<function name found above>"

// previews mirrors the built-in actions (actions.go).
var previews = map[string]func(p previewCtx) []PreviewCommand{
	"ecs.force_new_deployment": func(p previewCtx) []PreviewCommand {
		return []PreviewCommand{p.describeService(),
			p.aws(true, "ecs", "update-service", "--cluster", p.cluster(), "--service", p.svc, "--force-new-deployment", "--query", "service.serviceName")}
	},
	"ecs.set_desired_count": func(p previewCtx) []PreviewCommand {
		return []PreviewCommand{p.describeService(),
			p.aws(true, "ecs", "update-service", "--cluster", p.cluster(), "--service", p.svc, "--desired-count", p.arg("count"), "--query", "service.desiredCount")}
	},
	"ecs.rollback_task_definition": func(p previewCtx) []PreviewCommand {
		return []PreviewCommand{p.describeService(),
			p.aws(false, "ecs", "list-task-definitions", "--family-prefix", "<family of the current revision>", "--status", "ACTIVE", "--sort", "DESC"),
			p.aws(true, "ecs", "update-service", "--cluster", p.cluster(), "--service", p.svc, "--task-definition", "<previous ACTIVE revision>", "--query", "service.taskDefinition")}
	},
	"ecs.raise_memory": func(p previewCtx) []PreviewCommand {
		return []PreviewCommand{p.describeService(),
			p.aws(false, "ecs", "describe-task-definition", "--task-definition", "<current revision>", "--include", "TAGS"),
			p.aws(true, "ecs", "register-task-definition", "--cli-input-json", "file://<temp file: current revision with task memory "+p.arg("memory_mib")+" MiB (at most "+p.arg("max_factor")+"x, cap "+p.arg("cap_mib")+")>", "--query", "taskDefinition.taskDefinitionArn"),
			p.aws(true, "ecs", "update-service", "--cluster", p.cluster(), "--service", p.svc, "--task-definition", "<new revision>", "--query", "service.taskDefinition")}
	},
	"ecs.set_env": func(p previewCtx) []PreviewCommand {
		return []PreviewCommand{p.describeService(),
			p.aws(false, "ecs", "describe-task-definition", "--task-definition", "<current revision>", "--include", "TAGS"),
			p.aws(true, "ecs", "register-task-definition", "--cli-input-json", "file://<temp file: current revision with "+p.arg("name")+"="+p.arg("value")+">", "--query", "taskDefinition.taskDefinitionArn"),
			p.aws(true, "ecs", "update-service", "--cluster", p.cluster(), "--service", p.svc, "--task-definition", "<new revision>", "--query", "service.taskDefinition")}
	},
	"ecs.wait_stable": func(p previewCtx) []PreviewCommand {
		c := p.aws(true, "ecs", "wait", "services-stable", "--cluster", p.cluster(), "--services", p.svc)
		c.Line += "   # timeout " + p.arg("timeout_seconds") + "s"
		return []PreviewCommand{c}
	},
	"k8s.rollout_restart": func(p previewCtx) []PreviewCommand {
		return []PreviewCommand{p.kubectl(false, "get", "deployment/"+p.svc, "-o", "jsonpath={.spec.replicas}"),
			p.kubectl(true, "rollout", "restart", "deployment/"+p.svc)}
	},
	"k8s.scale": func(p previewCtx) []PreviewCommand {
		return []PreviewCommand{p.kubectl(false, "get", "deployment/"+p.svc, "-o", "jsonpath={.spec.replicas}"),
			p.kubectl(true, "scale", "deployment/"+p.svc, "--replicas="+p.arg("replicas"))}
	},
	"k8s.rollout_undo": func(p previewCtx) []PreviewCommand {
		return []PreviewCommand{p.kubectl(false, "get", "deployment/"+p.svc, "-o", "jsonpath="+revisionPath),
			p.kubectl(true, "rollout", "undo", "deployment/"+p.svc)}
	},
	"k8s.rollout_status": func(p previewCtx) []PreviewCommand {
		return []PreviewCommand{p.kubectl(true, "rollout", "status", "deployment/"+p.svc, "--timeout="+p.arg("timeout_seconds")+"s")}
	},
	"lambda.raise_timeout": func(p previewCtx) []PreviewCommand {
		return []PreviewCommand{p.lambdaLookup(),
			p.aws(true, "lambda", "update-function-configuration", "--function-name", fnPH, "--timeout", p.arg("timeout_seconds"), "--query", "Timeout")}
	},
	"lambda.raise_memory": func(p previewCtx) []PreviewCommand {
		return []PreviewCommand{p.lambdaLookup(),
			p.aws(true, "lambda", "update-function-configuration", "--function-name", fnPH, "--memory-size", p.arg("memory_mb"), "--query", "MemorySize")}
	},
	"lambda.wait_updated": func(p previewCtx) []PreviewCommand {
		return []PreviewCommand{p.lambdaLookup(), p.aws(true, "lambda", "wait", "function-updated-v2", "--function-name", fnPH)}
	},
}

// Preview returns the dry run of a resolved runbook. It never executes a command. e supplies the
// target (region, cluster, kubeconfig, app); empty fields are shown as placeholders.
func Preview(e *Exec, r *Resolved) ([]PreviewStep, error) {
	if e == nil {
		e = &Exec{}
	}
	var out []PreviewStep
	for i, s := range r.Runbook.Steps {
		a, ok := actions[s.Action]
		pv, pok := previews[s.Action]
		if !ok || !pok {
			return nil, fmt.Errorf("step %d: no preview for action %q", i+1, s.Action)
		}
		p := previewCtx{e: e, svc: r.Service, arg: func(n string) string { return r.arg(s, n) }}
		cmds := pv(p)
		if a.wait {
			for j := range cmds {
				cmds[j].Change = false // a wait only polls
			}
		}
		out = append(out, PreviewStep{Action: s.Action, Summary: a.summary, Wait: a.wait, Commands: cmds})
	}
	return out, nil
}

// SampleResolved resolves r for a preview without a deployment: the service is "<service>" (or
// the given one) and each other parameter takes the given value, else its minimum (int) or first
// allowed value (enum). It still applies the parameter limits.
func (r *Runbook) SampleResolved(service string, values map[string]string) (*Resolved, error) {
	if service == "" {
		service = "<service>"
	}
	if sp := r.Param(ServiceParam); sp != nil && service != "<service>" && !r.serviceNameOK(service) {
		return nil, reject("runbook %s acts only on services whose name matches %s; %q does not", r.ID, sp.Pattern, service)
	}
	res := &Resolved{Runbook: r, Service: service, Ints: map[string]int{}, Strings: map[string]string{ServiceParam: service}}
	for name := range values {
		if r.Param(name) == nil || name == ServiceParam {
			return nil, reject("runbook %s has no parameter %q", r.ID, name)
		}
	}
	for _, p := range r.Params {
		v, given := values[p.Name]
		switch p.Type {
		case TypeInt:
			n := *p.Min
			if given {
				var err error
				if n, err = strconv.Atoi(v); err != nil || n < *p.Min || n > *p.Max {
					return nil, reject("parameter %s=%q is outside its limits %d..%d", p.Name, v, *p.Min, *p.Max)
				}
			}
			res.Ints[p.Name] = n
		case TypeEnum:
			s := p.Allowed[0]
			if given {
				if !containsStr(p.Allowed, v) {
					return nil, reject("parameter %s=%q is not one of %s", p.Name, v, strings.Join(p.Allowed, ", "))
				}
				s = v
			}
			res.Strings[p.Name] = s
		case TypeString:
			if given {
				if !fullMatch(p.Pattern, v) {
					return nil, reject("parameter %s=%q does not match %s", p.Name, v, p.Pattern)
				}
				res.Strings[p.Name] = v
			} else {
				res.Strings[p.Name] = "<" + p.Name + ">"
			}
		}
	}
	return res, nil
}

func containsStr(l []string, v string) bool {
	for _, x := range l {
		if x == v {
			return true
		}
	}
	return false
}

// FormatPreview renders a dry run for the terminal.
func FormatPreview(r *Resolved, steps []PreviewStep) string {
	var b strings.Builder
	fmt.Fprintf(&b, "DRY RUN %s (risk: %s) %s — nothing is executed\n", r.Runbook.ID, r.Runbook.Risk, r.ParamsText())
	for i, s := range steps {
		kind := ""
		if s.Wait {
			kind = " (wait)"
		}
		fmt.Fprintf(&b, "\n  %d. %s%s: %s\n", i+1, s.Action, kind, s.Summary)
		for _, c := range s.Commands {
			tag := "read  "
			switch {
			case c.Change:
				tag = "change"
			case s.Wait:
				tag = "wait  "
			}
			fmt.Fprintf(&b, "     %s $ %s\n", tag, c.Line)
		}
	}
	return b.String()
}

// ActionSpec is the public shape of a built-in action: its runtime, argument types and the enum
// values each enum argument accepts (for guardrails validation).
type ActionSpec struct {
	Runtime string
	Args    map[string]string
	Enums   map[string][]string
	Wait    bool
}

// ActionSpecOf returns the spec of a built-in action.
func ActionSpecOf(name string) (ActionSpec, bool) {
	a, ok := actions[name]
	if !ok {
		return ActionSpec{}, false
	}
	return ActionSpec{Runtime: a.runtime, Args: a.args, Enums: a.enums, Wait: a.wait}, true
}

// Arg returns the value a step argument resolves to (a literal or a parameter value).
func (r *Resolved) Arg(s Step, name string) string { return r.arg(s, name) }
