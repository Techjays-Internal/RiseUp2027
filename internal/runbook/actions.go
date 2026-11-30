package runbook

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"sort"
	"strconv"
	"strings"
	"time"

	"infra-pilot/internal/execx"
)

// Runner executes external commands; replaceable in tests (no cloud is touched by unit tests).
type Runner func(ctx context.Context, c execx.Cmd) (execx.Result, error)

// Exec is how actions reach a deployment: the CLIs (aws, kubectl) through execx, the pipeline's
// exec environment, and the root Terraform outputs (cluster name, kubeconfig).
type Exec struct {
	Run        Runner   // nil = execx.Run
	Env        []string // pipeline ExecEnv (endpoint, profile, region of the target)
	Region     string
	Cluster    string // ECS cluster (root output cluster_name)
	Kubeconfig string // path of a kubeconfig file written from the root output kubeconfig
	App        string
	// Log receives every command exactly as it was run, with its result (actions.log).
	Log io.Writer
}

// Planned is one prepared step: what it will do (shown to the approver) and how to do it.
// Preparing only reads; the change happens in Apply, which re-checks the state it was
// prepared against so an approval never covers a different change.
type Planned struct {
	Action      string `json:"action"`
	Description string `json:"description"`
	Wait        bool   `json:"wait,omitempty"` // a wait/poll: its failure is reported, not fatal
	apply       applyFn
}

// applyFn performs the step. changed=false means the target state was already in place.
type applyFn func(ctx context.Context) (changed bool, detail string, err error)

// StepResult is the outcome of one step.
type StepResult struct {
	Action      string        `json:"action"`
	Description string        `json:"description"`
	Status      string        `json:"status"` // ok | unchanged | warning | failed | not-run
	Detail      string        `json:"detail,omitempty"`
	Duration    time.Duration `json:"duration_ns"`
}

// action is a built-in, typed action. args maps argument names to their type (all int today).
type action struct {
	runtime string
	args    map[string]string
	wait    bool
	summary string
	prepare func(ctx context.Context, e *Exec, svc string, arg func(string) int) (string, applyFn, error)
}

// actions is the closed set of things a runbook can do. Adding one is a code change with tests
// and review, by design.
var actions = map[string]action{
	"ecs.force_new_deployment": {runtime: "serverless-container", summary: "replace the service's tasks with new ones (same task definition)",
		prepare: ecsForceNewDeployment},
	"ecs.set_desired_count": {runtime: "serverless-container", args: map[string]string{"count": TypeInt}, summary: "set the service's desired task count",
		prepare: ecsSetDesiredCount},
	"ecs.rollback_task_definition": {runtime: "serverless-container", summary: "move the service to the previous ACTIVE task definition revision",
		prepare: ecsRollback},
	"ecs.raise_memory": {runtime: "serverless-container", args: map[string]string{"memory_mib": TypeInt, "max_factor": TypeInt, "cap_mib": TypeInt},
		summary: "register a task definition revision with more memory and roll the service to it", prepare: ecsRaiseMemory},
	"ecs.wait_stable": {runtime: "serverless-container", args: map[string]string{"timeout_seconds": TypeInt}, wait: true,
		summary: "wait until the service's deployment is stable", prepare: ecsWaitStable},
	"k8s.rollout_restart": {runtime: "kubernetes", summary: "restart the Deployment's pods (rolling)", prepare: k8sRolloutRestart},
	"k8s.scale": {runtime: "kubernetes", args: map[string]string{"replicas": TypeInt}, summary: "set the Deployment's replica count",
		prepare: k8sScale},
	"k8s.rollout_undo": {runtime: "kubernetes", summary: "roll the Deployment back to its previous revision", prepare: k8sRolloutUndo},
	"k8s.rollout_status": {runtime: "kubernetes", args: map[string]string{"timeout_seconds": TypeInt}, wait: true,
		summary: "wait until the Deployment has rolled out", prepare: k8sRolloutStatus},
	"lambda.raise_timeout": {runtime: "function", args: map[string]string{"timeout_seconds": TypeInt, "cap_seconds": TypeInt},
		summary: "raise the function's timeout", prepare: lambdaRaiseTimeout},
	"lambda.raise_memory": {runtime: "function", args: map[string]string{"memory_mb": TypeInt, "max_factor": TypeInt, "cap_mb": TypeInt},
		summary: "raise the function's memory", prepare: lambdaRaiseMemory},
	"lambda.wait_updated": {runtime: "function", wait: true, summary: "wait until the function's update has finished",
		prepare: lambdaWaitUpdated},
}

// ActionNames lists the built-in actions, sorted.
func ActionNames() []string {
	var out []string
	for n := range actions {
		out = append(out, n)
	}
	sort.Strings(out)
	return out
}

// Prepare inspects the current state (read-only) and returns the concrete steps of a resolved
// runbook, each with a description of exactly what it will change.
func Prepare(ctx context.Context, e *Exec, r *Resolved) ([]Planned, error) {
	var out []Planned
	for i, s := range r.Runbook.Steps {
		a := actions[s.Action]
		desc, fn, err := a.prepare(ctx, e, r.Service, func(n string) int { return r.intArg(s, n) })
		if err != nil {
			return nil, fmt.Errorf("step %d (%s): %w", i+1, s.Action, err)
		}
		out = append(out, Planned{Action: s.Action, Description: desc, Wait: a.wait, apply: fn})
	}
	return out, nil
}

// Execute runs prepared steps in order. It stops at the first failed change (a wait that times
// out is a warning: the re-verification that follows decides whether the service recovered).
func Execute(ctx context.Context, e *Exec, steps []Planned) ([]StepResult, error) {
	res := make([]StepResult, len(steps))
	for i, s := range steps {
		res[i] = StepResult{Action: s.Action, Description: s.Description, Status: "not-run"}
	}
	for i, s := range steps {
		e.logf("# step %d/%d %s: %s", i+1, len(steps), s.Action, s.Description)
		start := time.Now()
		changed, detail, err := s.apply(ctx)
		res[i].Duration, res[i].Detail = time.Since(start), detail
		switch {
		case err != nil && s.Wait:
			res[i].Status, res[i].Detail = "warning", err.Error()
		case err != nil:
			res[i].Status, res[i].Detail = "failed", err.Error()
			e.logf("# step %d failed: %v", i+1, err)
			return res, fmt.Errorf("step %d (%s) failed: %w", i+1, s.Action, err)
		case !changed:
			res[i].Status = "unchanged"
		default:
			res[i].Status = "ok"
		}
		e.logf("# step %d %s %s", i+1, res[i].Status, detail)
	}
	return res, nil
}

// ---------------------------------------------------------------- command helpers

func (e *Exec) logf(f string, a ...any) {
	if e.Log != nil {
		fmt.Fprintf(e.Log, "%s "+f+"\n", append([]any{time.Now().UTC().Format(time.RFC3339)}, a...)...)
	}
}

func (e *Exec) run(ctx context.Context, timeout time.Duration, name string, args ...string) (string, error) {
	e.logf("$ %s %s", name, strings.Join(quoteArgs(args), " "))
	run := e.Run
	if run == nil {
		run = execx.Run
	}
	res, err := run(ctx, execx.Cmd{Name: name, Args: args, Env: e.Env, Timeout: timeout})
	if err != nil {
		e.logf("  -> error: %s", firstLine(err.Error()))
		return res.Stdout, err
	}
	e.logf("  -> ok (%s)", res.Duration.Round(time.Millisecond))
	return res.Stdout, nil
}

// aws runs the AWS CLI in the target's region with JSON output.
func (e *Exec) aws(ctx context.Context, timeout time.Duration, args ...string) (string, error) {
	return e.run(ctx, timeout, "aws", append(args, "--region", e.Region, "--output", "json")...)
}

// kubectl runs kubectl against the cluster of the root output `kubeconfig`, as health checks do.
func (e *Exec) kubectl(ctx context.Context, timeout time.Duration, args ...string) (string, error) {
	if strings.TrimSpace(e.Kubeconfig) == "" {
		return "", errors.New("no kubeconfig output to reach the cluster")
	}
	return e.run(ctx, timeout, "kubectl", append([]string{"--kubeconfig", e.Kubeconfig}, args...)...)
}

func quoteArgs(a []string) []string {
	out := make([]string, len(a))
	for i, s := range a {
		if s == "" || strings.ContainsAny(s, " \t\"'$") {
			out[i] = strconv.Quote(s)
		} else {
			out[i] = s
		}
	}
	return out
}

func firstLine(s string) string { l, _, _ := strings.Cut(strings.TrimSpace(s), "\n"); return l }

const cliTimeout = 2 * time.Minute

// ---------------------------------------------------------------- ECS

type ecsService struct {
	Status         string `json:"status"`
	DesiredCount   int    `json:"desiredCount"`
	RunningCount   int    `json:"runningCount"`
	PendingCount   int    `json:"pendingCount"`
	TaskDefinition string `json:"taskDefinition"`
}

func (e *Exec) ecsService(ctx context.Context, svc string) (*ecsService, error) {
	if e.Cluster == "" {
		return nil, errors.New("no ECS cluster name (root output cluster_name)")
	}
	out, err := e.aws(ctx, cliTimeout, "ecs", "describe-services", "--cluster", e.Cluster, "--services", svc)
	if err != nil {
		return nil, err
	}
	var d struct {
		Services []ecsService `json:"services"`
	}
	if err := json.Unmarshal([]byte(out), &d); err != nil {
		return nil, fmt.Errorf("describe-services: %w", err)
	}
	if len(d.Services) != 1 || d.Services[0].Status != "ACTIVE" {
		return nil, fmt.Errorf("ECS service %s not found (or not ACTIVE) in cluster %s", svc, e.Cluster)
	}
	return &d.Services[0], nil
}

// parseTaskDef splits ".../task-definition/<family>:<revision>".
func parseTaskDef(arn string) (family string, rev int, err error) {
	s := arn[strings.LastIndex(arn, "/")+1:]
	f, r, ok := strings.Cut(s, ":")
	if n, cerr := strconv.Atoi(r); ok && cerr == nil {
		return f, n, nil
	}
	return "", 0, fmt.Errorf("unexpected task definition %q", arn)
}

func shortTD(arn string) string { return arn[strings.LastIndex(arn, "/")+1:] }

func ecsForceNewDeployment(ctx context.Context, e *Exec, svc string, _ func(string) int) (string, applyFn, error) {
	cur, err := e.ecsService(ctx, svc)
	if err != nil {
		return "", nil, err
	}
	desc := fmt.Sprintf("force a new deployment of ECS service %s (cluster %s, %s, %d/%d running): tasks are replaced one by one", svc, e.Cluster, shortTD(cur.TaskDefinition), cur.RunningCount, cur.DesiredCount)
	return desc, func(ctx context.Context) (bool, string, error) {
		// Not idempotent by nature: each call starts a new deployment (harmless, but it is a restart).
		_, err := e.aws(ctx, cliTimeout, "ecs", "update-service", "--cluster", e.Cluster, "--service", svc, "--force-new-deployment", "--query", "service.serviceName")
		return err == nil, "new deployment started", err
	}, nil
}

func ecsSetDesiredCount(ctx context.Context, e *Exec, svc string, arg func(string) int) (string, applyFn, error) {
	n := arg("count")
	cur, err := e.ecsService(ctx, svc)
	if err != nil {
		return "", nil, err
	}
	desc := fmt.Sprintf("set desired count of ECS service %s from %d to %d (running now: %d)", svc, cur.DesiredCount, n, cur.RunningCount)
	return desc, func(ctx context.Context) (bool, string, error) {
		now, err := e.ecsService(ctx, svc)
		if err != nil {
			return false, "", err
		}
		if now.DesiredCount == n {
			return false, fmt.Sprintf("desired count already %d", n), nil
		}
		_, err = e.aws(ctx, cliTimeout, "ecs", "update-service", "--cluster", e.Cluster, "--service", svc, "--desired-count", strconv.Itoa(n), "--query", "service.desiredCount")
		return err == nil, fmt.Sprintf("desired count %d -> %d", now.DesiredCount, n), err
	}, nil
}

func ecsRollback(ctx context.Context, e *Exec, svc string, _ func(string) int) (string, applyFn, error) {
	cur, err := e.ecsService(ctx, svc)
	if err != nil {
		return "", nil, err
	}
	family, rev, err := parseTaskDef(cur.TaskDefinition)
	if err != nil {
		return "", nil, err
	}
	out, err := e.aws(ctx, cliTimeout, "ecs", "list-task-definitions", "--family-prefix", family, "--status", "ACTIVE", "--sort", "DESC")
	if err != nil {
		return "", nil, err
	}
	var l struct {
		Arns []string `json:"taskDefinitionArns"`
	}
	if err := json.Unmarshal([]byte(out), &l); err != nil {
		return "", nil, fmt.Errorf("list-task-definitions: %w", err)
	}
	target, best := "", 0
	for _, a := range l.Arns {
		// --family-prefix also matches longer families ("api" matches "api-worker"): compare exactly.
		if f, r, err := parseTaskDef(a); err == nil && f == family && r < rev && r > best {
			target, best = a, r
		}
	}
	if target == "" {
		return "", nil, fmt.Errorf("no ACTIVE revision of %s older than %d to roll back to", family, rev)
	}
	desc := fmt.Sprintf("roll back ECS service %s from %s to %s (the previous ACTIVE revision)", svc, shortTD(cur.TaskDefinition), shortTD(target))
	from := cur.TaskDefinition
	return desc, func(ctx context.Context) (bool, string, error) {
		now, err := e.ecsService(ctx, svc)
		if err != nil {
			return false, "", err
		}
		switch now.TaskDefinition {
		case target:
			return false, "already on " + shortTD(target), nil
		case from:
		default:
			// Rolling back "one revision" from a different starting point is not what was approved.
			return false, "", fmt.Errorf("service moved to %s since approval (approved: %s -> %s); triage again", shortTD(now.TaskDefinition), shortTD(from), shortTD(target))
		}
		_, err = e.aws(ctx, cliTimeout, "ecs", "update-service", "--cluster", e.Cluster, "--service", svc, "--task-definition", target, "--query", "service.taskDefinition")
		return err == nil, shortTD(from) + " -> " + shortTD(target), err
	}, nil
}

// describeTaskDef returns a task definition as generic JSON (so fields infra-pilot does not
// model survive re-registration) and its tags.
func (e *Exec) describeTaskDef(ctx context.Context, arn string) (map[string]any, []any, error) {
	out, err := e.aws(ctx, cliTimeout, "ecs", "describe-task-definition", "--task-definition", arn, "--include", "TAGS")
	if err != nil {
		return nil, nil, err
	}
	var d struct {
		TD   map[string]any `json:"taskDefinition"`
		Tags []any          `json:"tags"`
	}
	if err := json.Unmarshal([]byte(out), &d); err != nil || d.TD == nil {
		return nil, nil, fmt.Errorf("describe-task-definition: unexpected output")
	}
	return d.TD, d.Tags, nil
}

// registerable are the describe-task-definition fields register-task-definition accepts.
var registerable = []string{"family", "taskRoleArn", "executionRoleArn", "networkMode", "containerDefinitions", "volumes",
	"placementConstraints", "requiresCompatibilities", "cpu", "memory", "pidMode", "ipcMode", "proxyConfiguration",
	"inferenceAccelerators", "ephemeralStorage", "runtimePlatform", "enableFaultInjection"}

// registerFrom registers a new revision from td after mutate, and returns its ARN.
func (e *Exec) registerFrom(ctx context.Context, td map[string]any, tags []any, note string, mutate func(map[string]any)) (string, error) {
	in := map[string]any{}
	for _, k := range registerable {
		if v, ok := td[k]; ok {
			in[k] = v
		}
	}
	if len(tags) > 0 {
		in["tags"] = tags
	}
	mutate(in)
	b, err := json.Marshal(in)
	if err != nil {
		return "", err
	}
	f, err := os.CreateTemp("", "infra-pilot-taskdef-*.json")
	if err != nil {
		return "", err
	}
	defer os.Remove(f.Name())
	if _, err := f.Write(b); err != nil {
		f.Close()
		return "", err
	}
	f.Close()
	// The input file holds the full task definition (non-secret settings included): the log
	// records what changed instead of its contents.
	e.logf("# register-task-definition input: %s", note)
	out, err := e.aws(ctx, cliTimeout, "ecs", "register-task-definition", "--cli-input-json", "file://"+f.Name(), "--query", "taskDefinition.taskDefinitionArn")
	if err != nil {
		return "", err
	}
	var arn string
	if err := json.Unmarshal([]byte(out), &arn); err != nil || arn == "" {
		return "", fmt.Errorf("register-task-definition: no ARN in output")
	}
	return arn, nil
}

func tdInt(td map[string]any, key string) int {
	switch v := td[key].(type) {
	case string:
		n, _ := strconv.Atoi(v)
		return n
	case float64:
		return int(v)
	}
	return 0
}

func isFargate(td map[string]any) bool {
	rc, _ := td["requiresCompatibilities"].([]any)
	for _, c := range rc {
		if c == "FARGATE" {
			return true
		}
	}
	return false
}

// FargateMemoryValid reports whether task memory (MiB) is allowed with task cpu units on Fargate.
func FargateMemoryValid(cpu, mem int) bool {
	step := func(lo, hi, by int) bool { return mem >= lo && mem <= hi && mem%by == 0 }
	switch cpu {
	case 256:
		return mem == 512 || mem == 1024 || mem == 2048
	case 512:
		return step(1024, 4096, 1024)
	case 1024:
		return step(2048, 8192, 1024)
	case 2048:
		return step(4096, 16384, 1024)
	case 4096:
		return step(8192, 30720, 1024)
	case 8192:
		return step(16384, 61440, 4096)
	case 16384:
		return step(32768, 122880, 8192)
	}
	return false
}

// raiseCheck enforces a relative cap on top of the parameter's absolute limits: the value must
// grow, by at most factor x the current value, and stay within cap.
func raiseCheck(what string, cur, want, factor, limit int) error {
	switch {
	case cur <= 0:
		return fmt.Errorf("current %s is unknown", what)
	case want <= cur:
		return fmt.Errorf("%s %d is not above the current %d", what, want, cur)
	case want > cur*factor:
		return fmt.Errorf("%s %d is more than %dx the current %d", what, want, factor, cur)
	case want > limit:
		return fmt.Errorf("%s %d is above the cap %d", what, want, limit)
	}
	return nil
}

func ecsRaiseMemory(ctx context.Context, e *Exec, svc string, arg func(string) int) (string, applyFn, error) {
	want, factor, limit := arg("memory_mib"), arg("max_factor"), arg("cap_mib")
	cur, err := e.ecsService(ctx, svc)
	if err != nil {
		return "", nil, err
	}
	td, tags, err := e.describeTaskDef(ctx, cur.TaskDefinition)
	if err != nil {
		return "", nil, err
	}
	mem, cpu := tdInt(td, "memory"), tdInt(td, "cpu")
	if err := raiseCheck("task memory (MiB)", mem, want, factor, limit); err != nil {
		return "", nil, err
	}
	if isFargate(td) && !FargateMemoryValid(cpu, want) {
		return "", nil, fmt.Errorf("Fargate does not allow %d MiB with %d CPU units; choose a valid size for this CPU", want, cpu)
	}
	from := cur.TaskDefinition
	desc := fmt.Sprintf("register a new revision of %s with task memory %d -> %d MiB (container hard limits scaled by the same ratio) and roll ECS service %s to it", shortTD(from), mem, want, svc)
	return desc, func(ctx context.Context) (bool, string, error) {
		now, err := e.ecsService(ctx, svc)
		if err != nil {
			return false, "", err
		}
		if now.TaskDefinition != from {
			if ntd, _, err := e.describeTaskDef(ctx, now.TaskDefinition); err == nil && tdInt(ntd, "memory") >= want {
				return false, fmt.Sprintf("already on %s with %d MiB", shortTD(now.TaskDefinition), tdInt(ntd, "memory")), nil
			}
			return false, "", fmt.Errorf("service moved to %s since approval (approved from %s); triage again", shortTD(now.TaskDefinition), shortTD(from))
		}
		arn, err := e.registerFrom(ctx, td, tags, fmt.Sprintf("%s with memory %d -> %d", shortTD(from), mem, want), func(in map[string]any) {
			in["memory"] = strconv.Itoa(want)
			scaleContainerMemory(in, mem, want)
		})
		if err != nil {
			return false, "", err
		}
		_, err = e.aws(ctx, cliTimeout, "ecs", "update-service", "--cluster", e.Cluster, "--service", svc, "--task-definition", arn, "--query", "service.taskDefinition")
		return err == nil, fmt.Sprintf("registered %s (%d MiB); service rolling to it", shortTD(arn), want), err
	}, nil
}

// scaleContainerMemory keeps each container's hard limit at the same share of the task memory,
// so raising the task memory actually gives the containers more.
func scaleContainerMemory(td map[string]any, from, to int) {
	cds, _ := td["containerDefinitions"].([]any)
	for _, c := range cds {
		cd, ok := c.(map[string]any)
		if !ok {
			continue
		}
		if m, ok := cd["memory"].(float64); ok && m > 0 {
			cd["memory"] = float64(int(m) * to / from)
		}
	}
}

func ecsWaitStable(ctx context.Context, e *Exec, svc string, arg func(string) int) (string, applyFn, error) {
	secs := arg("timeout_seconds")
	desc := fmt.Sprintf("wait up to %ds until ECS service %s is stable", secs, svc)
	return desc, func(ctx context.Context) (bool, string, error) {
		_, err := e.aws(ctx, time.Duration(secs)*time.Second, "ecs", "wait", "services-stable", "--cluster", e.Cluster, "--services", svc)
		if err != nil {
			return false, "", fmt.Errorf("not stable within %ds: %s", secs, firstLine(err.Error()))
		}
		return true, "stable", nil
	}, nil
}

// ---------------------------------------------------------------- Kubernetes

func (e *Exec) k8sField(ctx context.Context, svc, jsonpath string) (string, error) {
	out, err := e.kubectl(ctx, cliTimeout, "get", "deployment/"+svc, "-o", "jsonpath="+jsonpath)
	if err != nil {
		return "", fmt.Errorf("Deployment %s: %s", svc, firstLine(err.Error()))
	}
	return strings.TrimSpace(out), nil
}

func k8sRolloutRestart(ctx context.Context, e *Exec, svc string, _ func(string) int) (string, applyFn, error) {
	rep, err := e.k8sField(ctx, svc, "{.spec.replicas}")
	if err != nil {
		return "", nil, err
	}
	desc := fmt.Sprintf("rolling restart of Deployment %s (%s replica(s); pods replaced one by one)", svc, rep)
	return desc, func(ctx context.Context) (bool, string, error) {
		_, err := e.kubectl(ctx, cliTimeout, "rollout", "restart", "deployment/"+svc)
		return err == nil, "restart triggered", err
	}, nil
}

func k8sScale(ctx context.Context, e *Exec, svc string, arg func(string) int) (string, applyFn, error) {
	n := arg("replicas")
	rep, err := e.k8sField(ctx, svc, "{.spec.replicas}")
	if err != nil {
		return "", nil, err
	}
	desc := fmt.Sprintf("scale Deployment %s from %s to %d replica(s)", svc, rep, n)
	return desc, func(ctx context.Context) (bool, string, error) {
		now, err := e.k8sField(ctx, svc, "{.spec.replicas}")
		if err != nil {
			return false, "", err
		}
		if now == strconv.Itoa(n) {
			return false, fmt.Sprintf("already %d replica(s)", n), nil
		}
		_, err = e.kubectl(ctx, cliTimeout, "scale", "deployment/"+svc, "--replicas="+strconv.Itoa(n))
		return err == nil, fmt.Sprintf("replicas %s -> %d", now, n), err
	}, nil
}

const revisionPath = `{.metadata.annotations.deployment\.kubernetes\.io/revision}`

func k8sRolloutUndo(ctx context.Context, e *Exec, svc string, _ func(string) int) (string, applyFn, error) {
	rev, err := e.k8sField(ctx, svc, revisionPath)
	if err != nil {
		return "", nil, err
	}
	if n, _ := strconv.Atoi(rev); n < 2 {
		return "", nil, fmt.Errorf("Deployment %s has no previous revision to roll back to (revision %q)", svc, rev)
	}
	desc := fmt.Sprintf("roll back Deployment %s from revision %s to its previous revision (kubectl rollout undo)", svc, rev)
	return desc, func(ctx context.Context) (bool, string, error) {
		now, err := e.k8sField(ctx, svc, revisionPath)
		if err != nil {
			return false, "", err
		}
		if now != rev {
			// An undo is relative: from another revision it would restore something not approved.
			return false, "", fmt.Errorf("Deployment %s changed since approval (revision %s, approved at %s); triage again", svc, now, rev)
		}
		_, err = e.kubectl(ctx, cliTimeout, "rollout", "undo", "deployment/"+svc)
		return err == nil, "undo from revision " + rev, err
	}, nil
}

func k8sRolloutStatus(ctx context.Context, e *Exec, svc string, arg func(string) int) (string, applyFn, error) {
	secs := arg("timeout_seconds")
	desc := fmt.Sprintf("wait up to %ds for Deployment %s to roll out", secs, svc)
	return desc, func(ctx context.Context) (bool, string, error) {
		_, err := e.kubectl(ctx, time.Duration(secs+30)*time.Second, "rollout", "status", "deployment/"+svc, fmt.Sprintf("--timeout=%ds", secs))
		if err != nil {
			return false, "", fmt.Errorf("not rolled out within %ds: %s", secs, firstLine(err.Error()))
		}
		return true, "rolled out", nil
	}, nil
}

// ---------------------------------------------------------------- Lambda

type lambdaConfig struct {
	FunctionName string `json:"FunctionName"`
	Timeout      int    `json:"Timeout"`
	MemorySize   int    `json:"MemorySize"`
}

// lambdaFunction finds the function of a service. Generated Terraform names functions
// "<app>-<service>" (the library module uses var.name as is); a bare service name is the fallback.
func (e *Exec) lambdaFunction(ctx context.Context, svc string) (*lambdaConfig, error) {
	var tried []string
	for _, name := range []string{e.App + "-" + svc, svc} {
		tried = append(tried, name)
		out, err := e.aws(ctx, cliTimeout, "lambda", "get-function-configuration", "--function-name", name)
		if err != nil {
			continue
		}
		var c lambdaConfig
		if json.Unmarshal([]byte(out), &c) == nil && c.FunctionName != "" {
			return &c, nil
		}
	}
	return nil, fmt.Errorf("no Lambda function for service %s (tried %s)", svc, strings.Join(tried, ", "))
}

func lambdaRaiseTimeout(ctx context.Context, e *Exec, svc string, arg func(string) int) (string, applyFn, error) {
	want, limit := arg("timeout_seconds"), arg("cap_seconds")
	fn, err := e.lambdaFunction(ctx, svc)
	if err != nil {
		return "", nil, err
	}
	// No relative cap for timeouts (a 3s default may legitimately need 30s): the absolute cap
	// bounds it. Passing want as the factor makes the relative check always hold.
	if err := raiseCheck("timeout (s)", fn.Timeout, want, want, limit); err != nil {
		return "", nil, err
	}
	desc := fmt.Sprintf("raise the timeout of Lambda function %s from %ds to %ds", fn.FunctionName, fn.Timeout, want)
	return desc, func(ctx context.Context) (bool, string, error) {
		now, err := e.lambdaFunction(ctx, svc)
		if err != nil {
			return false, "", err
		}
		if now.Timeout >= want {
			return false, fmt.Sprintf("timeout already %ds", now.Timeout), nil
		}
		_, err = e.aws(ctx, cliTimeout, "lambda", "update-function-configuration", "--function-name", fn.FunctionName, "--timeout", strconv.Itoa(want), "--query", "Timeout")
		return err == nil, fmt.Sprintf("timeout %ds -> %ds", now.Timeout, want), err
	}, nil
}

func lambdaRaiseMemory(ctx context.Context, e *Exec, svc string, arg func(string) int) (string, applyFn, error) {
	want, factor, limit := arg("memory_mb"), arg("max_factor"), arg("cap_mb")
	fn, err := e.lambdaFunction(ctx, svc)
	if err != nil {
		return "", nil, err
	}
	if err := raiseCheck("memory (MB)", fn.MemorySize, want, factor, limit); err != nil {
		return "", nil, err
	}
	desc := fmt.Sprintf("raise the memory of Lambda function %s from %d MB to %d MB", fn.FunctionName, fn.MemorySize, want)
	return desc, func(ctx context.Context) (bool, string, error) {
		now, err := e.lambdaFunction(ctx, svc)
		if err != nil {
			return false, "", err
		}
		if now.MemorySize >= want {
			return false, fmt.Sprintf("memory already %d MB", now.MemorySize), nil
		}
		_, err = e.aws(ctx, cliTimeout, "lambda", "update-function-configuration", "--function-name", fn.FunctionName, "--memory-size", strconv.Itoa(want), "--query", "MemorySize")
		return err == nil, fmt.Sprintf("memory %d -> %d MB", now.MemorySize, want), err
	}, nil
}

func lambdaWaitUpdated(ctx context.Context, e *Exec, svc string, _ func(string) int) (string, applyFn, error) {
	fn, err := e.lambdaFunction(ctx, svc)
	if err != nil {
		return "", nil, err
	}
	desc := fmt.Sprintf("wait until the update of Lambda function %s has finished", fn.FunctionName)
	return desc, func(ctx context.Context) (bool, string, error) {
		_, err := e.aws(ctx, 5*time.Minute, "lambda", "wait", "function-updated-v2", "--function-name", fn.FunctionName)
		if err != nil {
			return false, "", fmt.Errorf("update not finished: %s", firstLine(err.Error()))
		}
		return true, "updated", nil
	}, nil
}

// ---------------------------------------------------------------- read-only helpers for triage

// Command runs one read-only command (evidence collection) with the same logging as actions.
func (e *Exec) Command(ctx context.Context, timeout time.Duration, name string, args ...string) (string, error) {
	if name == "kubectl" {
		return e.kubectl(ctx, timeout, args...)
	}
	return e.run(ctx, timeout, name, args...)
}

// LambdaName returns the Lambda function name of a service.
func (e *Exec) LambdaName(ctx context.Context, svc string) (string, error) {
	fn, err := e.lambdaFunction(ctx, svc)
	if err != nil {
		return "", err
	}
	return fn.FunctionName, nil
}

// Fault scenarios are a DEMO TOOL: they break a dev deployment in a known way so triage can be
// shown end to end (deploy -> fault -> triage -> approve -> healed). They are deliberately not
// runbook actions: no runbook can reference them, and `infra-pilot fault` refuses every
// environment except dev and asks for the same approval as a deploy.

// Scenario is one injectable fault.
type Scenario struct {
	Name        string
	Runtime     string
	Description string
	Heals       string // the runbook(s) expected to heal it, for the demo script
	prepare     func(ctx context.Context, e *Exec, svc string) (string, applyFn, error)
}

// FaultMemoryMiB is the container hard limit ecs-bad-memory sets: the ECS minimum, so any real
// application process is OOM-killed shortly after start.
const FaultMemoryMiB = 6

// Scenarios lists the demo faults, sorted by name.
var Scenarios = []Scenario{
	{Name: "ecs-bad-memory", Runtime: "serverless-container", Heals: "ecs-rollback-task-definition",
		Description: fmt.Sprintf("register a task definition revision whose containers have a %d MiB hard memory limit and roll the service to it (tasks die OOM)", FaultMemoryMiB),
		prepare:     faultECSBadMemory},
	{Name: "ecs-scale-zero", Runtime: "serverless-container", Heals: "ecs-scale-service",
		Description: "set the service's desired count to 0", prepare: faultECSScaleZero},
	{Name: "ecs-stop-tasks", Runtime: "serverless-container", Heals: "ecs-restart-service (ECS also replaces stopped tasks by itself)",
		Description: "stop every running task of the service", prepare: faultECSStopTasks},
	{Name: "k8s-scale-zero", Runtime: "kubernetes", Heals: "k8s-scale-deployment",
		Description: "scale the Deployment to 0 replicas", prepare: faultK8sScaleZero},
}

// ScenarioNames lists the scenario names.
func ScenarioNames() []string {
	var out []string
	for _, s := range Scenarios {
		out = append(out, s.Name)
	}
	sort.Strings(out)
	return out
}

// GetScenario returns the scenario called name, or nil.
func GetScenario(name string) *Scenario {
	for i := range Scenarios {
		if Scenarios[i].Name == name {
			return &Scenarios[i]
		}
	}
	return nil
}

// PrepareFault inspects the service (read-only) and returns the single fault step.
func PrepareFault(ctx context.Context, e *Exec, sc *Scenario, svc string) ([]Planned, error) {
	desc, fn, err := sc.prepare(ctx, e, svc)
	if err != nil {
		return nil, err
	}
	return []Planned{{Action: "fault." + sc.Name, Description: desc, apply: fn}}, nil
}

func faultECSScaleZero(ctx context.Context, e *Exec, svc string) (string, applyFn, error) {
	desc, fn, err := ecsSetDesiredCount(ctx, e, svc, func(string) int { return 0 })
	return "[demo fault] " + desc, fn, err
}

func faultK8sScaleZero(ctx context.Context, e *Exec, svc string) (string, applyFn, error) {
	desc, fn, err := k8sScale(ctx, e, svc, func(string) int { return 0 })
	return "[demo fault] " + desc, fn, err
}

func faultECSStopTasks(ctx context.Context, e *Exec, svc string) (string, applyFn, error) {
	cur, err := e.ecsService(ctx, svc)
	if err != nil {
		return "", nil, err
	}
	desc := fmt.Sprintf("[demo fault] stop the %d running task(s) of ECS service %s", cur.RunningCount, svc)
	return desc, func(ctx context.Context) (bool, string, error) {
		out, err := e.aws(ctx, cliTimeout, "ecs", "list-tasks", "--cluster", e.Cluster, "--service-name", svc, "--desired-status", "RUNNING")
		if err != nil {
			return false, "", err
		}
		var l struct {
			Arns []string `json:"taskArns"`
		}
		if err := json.Unmarshal([]byte(out), &l); err != nil {
			return false, "", fmt.Errorf("list-tasks: %w", err)
		}
		for _, t := range l.Arns {
			if _, err := e.aws(ctx, cliTimeout, "ecs", "stop-task", "--cluster", e.Cluster, "--task", t,
				"--reason", "infra-pilot fault injection (demo)", "--query", "task.lastStatus"); err != nil {
				return false, "", err
			}
		}
		return len(l.Arns) > 0, fmt.Sprintf("stopped %d task(s)", len(l.Arns)), nil
	}, nil
}

func faultECSBadMemory(ctx context.Context, e *Exec, svc string) (string, applyFn, error) {
	cur, err := e.ecsService(ctx, svc)
	if err != nil {
		return "", nil, err
	}
	td, tags, err := e.describeTaskDef(ctx, cur.TaskDefinition)
	if err != nil {
		return "", nil, err
	}
	from := cur.TaskDefinition
	desc := fmt.Sprintf("[demo fault] register a new revision of %s with a %d MiB container memory limit and roll ECS service %s to it (the current revision stays ACTIVE for rollback)", shortTD(from), FaultMemoryMiB, svc)
	return desc, func(ctx context.Context) (bool, string, error) {
		arn, err := e.registerFrom(ctx, td, tags, fmt.Sprintf("%s with container memory %d MiB (demo fault)", shortTD(from), FaultMemoryMiB), func(in map[string]any) {
			cds, _ := in["containerDefinitions"].([]any)
			for _, c := range cds {
				if cd, ok := c.(map[string]any); ok {
					cd["memory"] = float64(FaultMemoryMiB)
					delete(cd, "memoryReservation") // must not exceed the hard limit
				}
			}
		})
		if err != nil {
			return false, "", err
		}
		_, err = e.aws(ctx, cliTimeout, "ecs", "update-service", "--cluster", e.Cluster, "--service", svc, "--task-definition", arn, "--query", "service.taskDefinition")
		return err == nil, fmt.Sprintf("service rolling to %s (%d MiB containers)", shortTD(arn), FaultMemoryMiB), err
	}, nil
}
