package runbook

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"slices"
	"sort"
	"strconv"
	"strings"
	"time"

	"infra-pilot/internal/execx"
	"infra-pilot/internal/term"
)

// Runner executes external commands; replaceable in tests (no cloud is touched by unit tests).
type Runner func(ctx context.Context, c execx.Cmd) (execx.Result, error)

// Exec is how actions reach a deployment: the CLIs (aws, kubectl) through execx, the pipeline's
// exec environment, and the root Terraform outputs (cluster name, kubeconfig).
type Exec struct {
	Run Runner   // nil = execx.Run
	Env []string // pipeline ExecEnv (endpoint, profile, region of the target)
	// ExecuteEnv, when set, replaces Env while Execute runs approved steps (their re-check,
	// change and wait): config runbooks.execute_profile. Prepare and every read outside
	// Execute keep Env. nil = Env for everything.
	ExecuteEnv []string
	executing  bool
	Region     string
	Cluster    string // ECS cluster (root output cluster_name)
	Kubeconfig string // path of a kubeconfig file written from the root output kubeconfig
	App        string
	// Log receives every command exactly as it was run, with its result (actions.log).
	Log io.Writer
	// RolledBackFrom lists task definitions ("family:revision") that an earlier approved
	// ecs.rollback_task_definition moved a service away from. A rollback never lands on one of
	// them: they were judged bad once (14 Dec final drill 3: the newest older ACTIVE revision
	// was drill 2's slow revision, already rolled back).
	RolledBackFrom map[string]bool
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

// action is a built-in, typed action. args maps argument names to their type (int or enum);
// enums holds the closed set of values each enum argument accepts (a runbook may narrow it with
// an enum param, never widen it).
type action struct {
	runtime string
	args    map[string]string
	enums   map[string][]string
	wait    bool
	summary string
	prepare func(ctx context.Context, e *Exec, svc string, arg func(string) int) (string, applyFn, error)
	// prepareStr is used instead of prepare by actions with enum arguments.
	prepareStr func(ctx context.Context, e *Exec, svc string, arg func(string) int, str func(string) string) (string, applyFn, error)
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
	"ecs.set_env": {runtime: "serverless-container", args: map[string]string{"name": TypeEnum, "value": TypeEnum},
		enums:      map[string][]string{"name": RouteEnvNames, "value": RouteEnvValues},
		summary:    "register a task definition revision with one allowlisted environment variable changed and roll the service to it",
		prepareStr: ecsSetEnv},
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
		ints := func(n string) int { return r.intArg(s, n) }
		var desc string
		var fn applyFn
		var err error
		if a.prepareStr != nil {
			desc, fn, err = a.prepareStr(ctx, e, r.Service, ints, func(n string) string { return r.arg(s, n) })
		} else {
			desc, fn, err = a.prepare(ctx, e, r.Service, ints)
		}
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
	e.executing = true
	defer func() { e.executing = false }()
	if e.ExecuteEnv != nil {
		for _, kv := range e.ExecuteEnv {
			if p, ok := strings.CutPrefix(kv, "AWS_PROFILE="); ok {
				e.logf("# executing with AWS profile %s (runbooks.execute_profile)", p)
			}
		}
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
	res, err := e.RunLogged(ctx, execx.Cmd{Name: name, Args: args, Env: e.env(), Timeout: timeout})
	return res.Stdout, err
}

// env is the environment of the next command: ExecuteEnv inside Execute when set, else Env.
func (e *Exec) env() []string {
	if e.executing && e.ExecuteEnv != nil {
		return e.ExecuteEnv
	}
	return e.Env
}

// RunLogged runs c with e.Run (default execx.Run) and records it and its outcome in e.Log
// (actions.log). It is an execx.AWSCmd Run hook.
func (e *Exec) RunLogged(ctx context.Context, c execx.Cmd) (execx.Result, error) {
	e.logf("$ %s %s", c.Name, strings.Join(quoteArgs(c.Args), " "))
	run := e.Run
	if run == nil {
		run = execx.Run
	}
	res, err := run(ctx, c)
	if err != nil {
		e.logf("  -> error: %s", term.FirstLine(err.Error()))
		return res, err
	}
	e.logf("  -> ok (%s)", res.Duration.Round(time.Millisecond))
	return res, nil
}

// aws runs the AWS CLI in the target's region with JSON output.
func (e *Exec) aws(ctx context.Context, timeout time.Duration, args ...string) (string, error) {
	return execx.AWS(ctx, execx.AWSCmd{Region: e.Region, Env: e.env(), Timeout: timeout, JSON: true, Run: e.RunLogged}, args...)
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
		if now.DesiredCount != cur.DesiredCount {
			// The approval was "from X to n": from another count it is a different change.
			return false, "", fmt.Errorf("service %s desired count moved to %d since approval (approved: %d -> %d); triage again", svc, now.DesiredCount, cur.DesiredCount, n)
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
	var skipped []string
	for _, a := range l.Arns {
		// --family-prefix also matches longer families ("api" matches "api-worker"): compare exactly.
		f, r, err := parseTaskDef(a)
		if err != nil || f != family || r >= rev {
			continue
		}
		if e.RolledBackFrom[shortTD(a)] {
			skipped = append(skipped, shortTD(a))
			continue
		}
		if r > best {
			target, best = a, r
		}
	}
	if target == "" {
		return "", nil, fmt.Errorf("no ACTIVE revision of %s older than %d to roll back to (skipped, rolled back from earlier: %v)", family, rev, skipped)
	}
	desc := fmt.Sprintf("roll back ECS service %s from %s to %s (the previous ACTIVE revision)", svc, shortTD(cur.TaskDefinition), shortTD(target))
	if len(skipped) > 0 {
		sort.Strings(skipped)
		desc += fmt.Sprintf("; skips %s (already rolled back from by an earlier approved rollback)", strings.Join(skipped, ", "))
	}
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
		_ = f.Close()
		return "", err
	}
	if err := f.Close(); err != nil {
		return "", err
	}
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
		return "", nil, fmt.Errorf("fargate does not allow %d MiB with %d CPU units; choose a valid size for this CPU", want, cpu)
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

// ---------------------------------------------------------------- LLM stack (model server + gateway)

// Service-name conventions of the Week 2 LLM stack. Runbooks restrict their service parameter
// with these patterns (llm-*.yaml), and the model fault scenarios refuse any other service, so a
// model runbook can never restart, re-route or break an ordinary application service.
const (
	ModelServicePattern   = `model|llm|llm-model|llm-server|model-server|ollama|llama-cpp|llamacpp|vllm`
	GatewayServicePattern = `gateway|llm-gateway|litellm|ai-gateway`
)

// RouteEnvNames are the only environment variables ecs.set_env may change: the gateway's routing
// switches (read by the LiteLLM config of the gateway image). RouteEnvValues are their only values.
var (
	RouteEnvNames  = []string{"LLM_PRIMARY_ROUTE", "LLM_FALLBACK_ROUTE"}
	RouteEnvValues = []string{"local", "hosted"}
)

// containerDefs returns the task definition's container definitions.
func containerDefs(td map[string]any) []map[string]any {
	var out []map[string]any
	cds, _ := td["containerDefinitions"].([]any)
	for _, c := range cds {
		if cd, ok := c.(map[string]any); ok {
			out = append(out, cd)
		}
	}
	return out
}

func containerName(cd map[string]any) string { n, _ := cd["name"].(string); return n }

// containerEnv returns a container's plain environment value for name.
func containerEnv(cd map[string]any, name string) (string, bool) {
	env, _ := cd["environment"].([]any)
	for _, kv := range env {
		if m, ok := kv.(map[string]any); ok && m["name"] == name {
			v, _ := m["value"].(string)
			return v, true
		}
	}
	return "", false
}

// setContainerEnv sets (or adds) one plain environment variable, leaving the others untouched.
func setContainerEnv(cd map[string]any, name, value string) {
	env, _ := cd["environment"].([]any)
	for _, kv := range env {
		if m, ok := kv.(map[string]any); ok && m["name"] == name {
			m["value"] = value
			return
		}
	}
	cd["environment"] = append(env, map[string]any{"name": name, "value": value})
}

// envTargets picks the containers whose variable name is to be set: those that already define
// it; else the only container; else the one container named like the service (or matching
// prefer). A variable held in secrets is refused: it is not a routing switch.
func envTargets(td map[string]any, name, svc, prefer string) ([]string, error) {
	cds := containerDefs(td)
	var defined, preferred []string
	for _, cd := range cds {
		sec, _ := cd["secrets"].([]any)
		for _, kv := range sec {
			if m, ok := kv.(map[string]any); ok && m["name"] == name {
				return nil, fmt.Errorf("container %s holds %s as a secret; refusing to override it", containerName(cd), name)
			}
		}
		if _, ok := containerEnv(cd, name); ok {
			defined = append(defined, containerName(cd))
		}
		if n := containerName(cd); n == svc || (prefer != "" && fullMatch(prefer, n)) {
			preferred = append(preferred, n)
		}
	}
	switch {
	case len(defined) > 0:
		return defined, nil
	case len(cds) == 1:
		return []string{containerName(cds[0])}, nil
	case len(preferred) == 1:
		return preferred, nil
	}
	return nil, fmt.Errorf("task definition has %d containers and none defines %s or is clearly the target; refusing to guess", len(cds), name)
}

// envState renders the current value of name in the target containers, e.g. "local" or "unset".
func envState(td map[string]any, name string, targets []string) (state string, allAt func(string) bool) {
	vals := map[string]string{}
	for _, cd := range containerDefs(td) {
		if slices.Contains(targets, containerName(cd)) {
			if v, ok := containerEnv(cd, name); ok {
				vals[containerName(cd)] = v
			} else {
				vals[containerName(cd)] = "unset"
			}
		}
	}
	var parts []string
	for _, t := range targets {
		parts = append(parts, vals[t])
	}
	slices.Sort(parts)
	parts = slices.Compact(parts)
	return strings.Join(parts, "/"), func(want string) bool {
		for _, t := range targets {
			if vals[t] != want {
				return false
			}
		}
		return len(targets) > 0
	}
}

// deepCopy clones a JSON-shaped value so a registration never mutates the prepared snapshot.
func deepCopy(td map[string]any) map[string]any {
	b, _ := json.Marshal(td)
	var out map[string]any
	_ = json.Unmarshal(b, &out)
	return out
}

func ecsSetEnv(ctx context.Context, e *Exec, svc string, _ func(string) int, str func(string) string) (string, applyFn, error) {
	name, value := str("name"), str("value")
	// Load-time validation already limits both; re-check here so no caller can widen them.
	if !slices.Contains(RouteEnvNames, name) {
		return "", nil, fmt.Errorf("environment variable %q is not allowlisted (allowed: %s)", name, strings.Join(RouteEnvNames, ", "))
	}
	if !slices.Contains(RouteEnvValues, value) {
		return "", nil, fmt.Errorf("value %q for %s is not allowed (allowed: %s)", value, name, strings.Join(RouteEnvValues, ", "))
	}
	cur, err := e.ecsService(ctx, svc)
	if err != nil {
		return "", nil, err
	}
	td, tags, err := e.describeTaskDef(ctx, cur.TaskDefinition)
	if err != nil {
		return "", nil, err
	}
	targets, err := envTargets(td, name, svc, GatewayServicePattern)
	if err != nil {
		return "", nil, err
	}
	state, allAt := envState(td, name, targets)
	from := cur.TaskDefinition
	if allAt(value) {
		desc := fmt.Sprintf("set %s=%s in container %s of ECS service %s: already %s on %s, no change", name, value, strings.Join(targets, ","), svc, value, shortTD(from))
		return desc, func(ctx context.Context) (bool, string, error) {
			return false, fmt.Sprintf("%s already %s on %s", name, value, shortTD(from)), nil
		}, nil
	}
	desc := fmt.Sprintf("register a new revision of %s with %s %s -> %s in container %s (nothing else changed) and roll ECS service %s to it",
		shortTD(from), name, state, value, strings.Join(targets, ","), svc)
	return desc, func(ctx context.Context) (bool, string, error) {
		now, err := e.ecsService(ctx, svc)
		if err != nil {
			return false, "", err
		}
		if now.TaskDefinition != from {
			if ntd, _, err := e.describeTaskDef(ctx, now.TaskDefinition); err == nil {
				if _, at := envState(ntd, name, targets); at(value) {
					return false, fmt.Sprintf("already on %s with %s=%s", shortTD(now.TaskDefinition), name, value), nil
				}
			}
			return false, "", fmt.Errorf("service moved to %s since approval (approved from %s); triage again", shortTD(now.TaskDefinition), shortTD(from))
		}
		arn, err := e.registerFrom(ctx, deepCopy(td), tags, fmt.Sprintf("%s with %s %s -> %s", shortTD(from), name, state, value), func(in map[string]any) {
			for _, cd := range containerDefs(in) {
				if slices.Contains(targets, containerName(cd)) {
					setContainerEnv(cd, name, value)
				}
			}
		})
		if err != nil {
			return false, "", err
		}
		_, err = e.aws(ctx, cliTimeout, "ecs", "update-service", "--cluster", e.Cluster, "--service", svc, "--task-definition", arn, "--query", "service.taskDefinition")
		return err == nil, fmt.Sprintf("registered %s (%s=%s); service rolling to it", shortTD(arn), name, value), err
	}, nil
}

func ecsWaitStable(ctx context.Context, e *Exec, svc string, arg func(string) int) (string, applyFn, error) {
	secs := arg("timeout_seconds")
	desc := fmt.Sprintf("wait up to %ds until ECS service %s is stable", secs, svc)
	return desc, func(ctx context.Context) (bool, string, error) {
		_, err := e.aws(ctx, time.Duration(secs)*time.Second, "ecs", "wait", "services-stable", "--cluster", e.Cluster, "--services", svc)
		if err != nil {
			return false, "", fmt.Errorf("not stable within %ds: %s", secs, term.FirstLine(err.Error()))
		}
		return true, "stable", nil
	}, nil
}

// ---------------------------------------------------------------- Kubernetes

func (e *Exec) k8sField(ctx context.Context, svc, jsonpath string) (string, error) {
	out, err := e.kubectl(ctx, cliTimeout, "get", "deployment/"+svc, "-o", "jsonpath="+jsonpath)
	if err != nil {
		return "", fmt.Errorf("deployment %s: %s", svc, term.FirstLine(err.Error()))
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
		if now != rep {
			// The approval was "from X to n": from another count it is a different change.
			return false, "", fmt.Errorf("deployment %s replicas moved to %s since approval (approved: %s -> %d); triage again", svc, now, rep, n)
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
		return "", nil, fmt.Errorf("deployment %s has no previous revision to roll back to (revision %q)", svc, rev)
	}
	desc := fmt.Sprintf("roll back Deployment %s from revision %s to its previous revision (kubectl rollout undo)", svc, rev)
	return desc, func(ctx context.Context) (bool, string, error) {
		now, err := e.k8sField(ctx, svc, revisionPath)
		if err != nil {
			return false, "", err
		}
		if now != rev {
			// An undo is relative: from another revision it would restore something not approved.
			return false, "", fmt.Errorf("deployment %s changed since approval (revision %s, approved at %s); triage again", svc, now, rev)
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
			return false, "", fmt.Errorf("not rolled out within %ds: %s", secs, term.FirstLine(err.Error()))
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
			return false, "", fmt.Errorf("update not finished: %s", term.FirstLine(err.Error()))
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
	{Name: "model-down", Runtime: "serverless-container", Heals: "ecs-scale-service count=1 (llm-switch-to-hosted keeps the gateway answering meanwhile)",
		Description: "set the model server service's desired count to 0 (the gateway loses its local model)", prepare: faultModelDown},
	{Name: "model-oom", Runtime: "serverless-container", Heals: "ecs-rollback-task-definition",
		Description: fmt.Sprintf("register a model server revision whose containers have a %d MiB hard memory limit (the server starts, then is OOM-killed loading the weights)", ModelFaultMemoryMiB),
		prepare:     faultModelOOM},
	{Name: "model-slow", Runtime: "serverless-container", Heals: "ecs-rollback-task-definition (llm-switch-to-hosted as mitigation)",
		Description: fmt.Sprintf("register a model server revision with the smallest Fargate CPU valid for its memory and %s=%s (llama.cpp llama-server inference threads)", ModelFaultThreadsEnv, ModelFaultThreads),
		prepare:     faultModelSlow},
}

// ModelFaultMemoryMiB is the container hard limit model-oom sets: enough for the server process
// to start, far too little to load any model's weights (even a 0.5B Q4 model needs ~400 MiB).
const ModelFaultMemoryMiB = 256

// model-slow sets llama.cpp's documented llama-server environment variable for --threads
// (LLAMA_ARG_THREADS, see the llama.cpp server README) to one thread, and lowers task CPU, so
// tokens/s drop sharply whatever server image runs (the CPU cut alone slows Ollama or vLLM too).
const (
	ModelFaultThreadsEnv = "LLAMA_ARG_THREADS"
	ModelFaultThreads    = "1"
)

// requireModelService keeps the model scenarios on model server services.
func requireModelService(scenario, svc string) error {
	if !fullMatch(ModelServicePattern, svc) {
		return fmt.Errorf("scenario %s only breaks a model server service (name matching %s); %q is not one", scenario, ModelServicePattern, svc)
	}
	return nil
}

// Fits reports whether the scenario can break a service of this name: the model-* scenarios only
// break model server services (ModelServicePattern), the others any service of their runtime.
func (sc *Scenario) Fits(svc string) bool {
	return !strings.HasPrefix(sc.Name, "model-") || fullMatch(ModelServicePattern, svc)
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
	return faultContainerMemory(ctx, e, svc, FaultMemoryMiB)
}

// faultContainerMemory registers a revision whose containers have a mib hard limit and rolls the
// service to it; the current revision stays ACTIVE, so ecs-rollback-task-definition heals it.
func faultContainerMemory(ctx context.Context, e *Exec, svc string, mib int) (string, applyFn, error) {
	cur, err := e.ecsService(ctx, svc)
	if err != nil {
		return "", nil, err
	}
	td, tags, err := e.describeTaskDef(ctx, cur.TaskDefinition)
	if err != nil {
		return "", nil, err
	}
	from := cur.TaskDefinition
	desc := fmt.Sprintf("[demo fault] register a new revision of %s with a %d MiB container memory limit and roll ECS service %s to it (the current revision stays ACTIVE for rollback)", shortTD(from), mib, svc)
	return desc, func(ctx context.Context) (bool, string, error) {
		arn, err := e.registerFrom(ctx, td, tags, fmt.Sprintf("%s with container memory %d MiB (demo fault)", shortTD(from), mib), func(in map[string]any) {
			for _, cd := range containerDefs(in) {
				cd["memory"] = float64(mib)
				if r, ok := cd["memoryReservation"].(float64); ok && r > float64(mib) {
					delete(cd, "memoryReservation") // must not exceed the hard limit
				}
			}
		})
		if err != nil {
			return false, "", err
		}
		_, err = e.aws(ctx, cliTimeout, "ecs", "update-service", "--cluster", e.Cluster, "--service", svc, "--task-definition", arn, "--query", "service.taskDefinition")
		return err == nil, fmt.Sprintf("service rolling to %s (%d MiB containers)", shortTD(arn), mib), err
	}, nil
}

func faultModelDown(ctx context.Context, e *Exec, svc string) (string, applyFn, error) {
	if err := requireModelService("model-down", svc); err != nil {
		return "", nil, err
	}
	desc, fn, err := ecsSetDesiredCount(ctx, e, svc, func(string) int { return 0 })
	return "[demo fault] " + desc, fn, err
}

func faultModelOOM(ctx context.Context, e *Exec, svc string) (string, applyFn, error) {
	if err := requireModelService("model-oom", svc); err != nil {
		return "", nil, err
	}
	return faultContainerMemory(ctx, e, svc, ModelFaultMemoryMiB)
}

// fargateCPUs are the Fargate task CPU sizes, smallest first.
var fargateCPUs = []int{256, 512, 1024, 2048, 4096, 8192, 16384}

// MinFargateCPU returns the smallest Fargate task CPU valid with mem MiB, or 0.
func MinFargateCPU(mem int) int {
	for _, c := range fargateCPUs {
		if FargateMemoryValid(c, mem) {
			return c
		}
	}
	return 0
}

func faultModelSlow(ctx context.Context, e *Exec, svc string) (string, applyFn, error) {
	if err := requireModelService("model-slow", svc); err != nil {
		return "", nil, err
	}
	cur, err := e.ecsService(ctx, svc)
	if err != nil {
		return "", nil, err
	}
	td, tags, err := e.describeTaskDef(ctx, cur.TaskDefinition)
	if err != nil {
		return "", nil, err
	}
	if !isFargate(td) {
		return "", nil, errors.New("scenario model-slow needs a Fargate task definition (task-level CPU)")
	}
	cpu, mem := tdInt(td, "cpu"), tdInt(td, "memory")
	minCPU := MinFargateCPU(mem)
	if cpu <= 0 || minCPU == 0 {
		return "", nil, fmt.Errorf("task CPU %d / memory %d MiB is not a Fargate size", cpu, mem)
	}
	targets, err := envTargets(td, ModelFaultThreadsEnv, svc, ModelServicePattern)
	if err != nil {
		return "", nil, err
	}
	state, allAt := envState(td, ModelFaultThreadsEnv, targets)
	if cpu <= minCPU && allAt(ModelFaultThreads) {
		return "", nil, fmt.Errorf("%s already runs at the minimum CPU (%d) with %s=%s: nothing to slow down", shortTD(cur.TaskDefinition), cpu, ModelFaultThreadsEnv, ModelFaultThreads)
	}
	from := cur.TaskDefinition
	desc := fmt.Sprintf("[demo fault] register a new revision of %s with task CPU %d -> %d units and %s %s -> %s in container %s, and roll ECS service %s to it (the current revision stays ACTIVE for rollback)",
		shortTD(from), cpu, minCPU, ModelFaultThreadsEnv, state, ModelFaultThreads, strings.Join(targets, ","), svc)
	return desc, func(ctx context.Context) (bool, string, error) {
		arn, err := e.registerFrom(ctx, deepCopy(td), tags, fmt.Sprintf("%s with cpu %d -> %d and %s=%s (demo fault)", shortTD(from), cpu, minCPU, ModelFaultThreadsEnv, ModelFaultThreads), func(in map[string]any) {
			in["cpu"] = strconv.Itoa(minCPU)
			for _, cd := range containerDefs(in) {
				// Container CPU reservations must fit inside the smaller task CPU.
				if c, ok := cd["cpu"].(float64); ok && c > 0 {
					cd["cpu"] = float64(int(c) * minCPU / cpu)
				}
				if slices.Contains(targets, containerName(cd)) {
					setContainerEnv(cd, ModelFaultThreadsEnv, ModelFaultThreads)
				}
			}
		})
		if err != nil {
			return false, "", err
		}
		_, err = e.aws(ctx, cliTimeout, "ecs", "update-service", "--cluster", e.Cluster, "--service", svc, "--task-definition", arn, "--query", "service.taskDefinition")
		return err == nil, fmt.Sprintf("service rolling to %s (cpu %d, %s=%s)", shortTD(arn), minCPU, ModelFaultThreadsEnv, ModelFaultThreads), err
	}, nil
}
