package runbook

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"

	"infra-pilot/internal/execx"
)

// fakeCLI answers aws/kubectl commands from rules (first match wins; once-rules are consumed)
// and records every command. Nothing reaches a cloud.
type fakeCLI struct {
	mu    sync.Mutex
	rules []*rule
	calls []string
	// files captures the content of --cli-input-json files (they are deleted after the call).
	files []string
}

type rule struct {
	match string
	out   string
	err   error
	once  bool
	used  bool
}

func (f *fakeCLI) on(match, out string) *fakeCLI {
	f.rules = append(f.rules, &rule{match: match, out: out})
	return f
}
func (f *fakeCLI) once(match, out string) *fakeCLI {
	f.rules = append(f.rules, &rule{match: match, out: out, once: true})
	return f
}
func (f *fakeCLI) fail(match string) *fakeCLI {
	f.rules = append(f.rules, &rule{match: match, err: errors.New("exit 1: boom")})
	return f
}

func (f *fakeCLI) run(_ context.Context, c execx.Cmd) (execx.Result, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	line := c.Name + " " + strings.Join(c.Args, " ")
	f.calls = append(f.calls, line)
	for _, a := range c.Args {
		if p, ok := strings.CutPrefix(a, "file://"); ok {
			b, _ := os.ReadFile(p)
			f.files = append(f.files, string(b))
		}
	}
	for _, r := range f.rules {
		if r.used || !strings.Contains(line, r.match) {
			continue
		}
		if r.once {
			r.used = true
		}
		return execx.Result{Stdout: r.out}, r.err
	}
	return execx.Result{}, errors.New("unexpected command: " + line)
}

func (f *fakeCLI) mutations() []string {
	var out []string
	for _, c := range f.calls {
		for _, verb := range []string{"update-service", "register-task-definition", "stop-task", "update-function-configuration",
			"rollout restart", "rollout undo", " scale "} {
			if strings.Contains(c, verb) {
				out = append(out, c)
				break
			}
		}
	}
	return out
}

func svcJSON(desired, running int, td string) string {
	return `{"services":[{"status":"ACTIVE","desiredCount":` + itoa(desired) + `,"runningCount":` + itoa(running) +
		`,"pendingCount":0,"taskDefinition":"arn:aws:ecs:us-east-1:000000000000:task-definition/` + td + `"}]}`
}

func itoa(n int) string { b, _ := json.Marshal(n); return string(b) }

func newExec(f *fakeCLI) (*Exec, *bytes.Buffer) {
	log := &bytes.Buffer{}
	return &Exec{Run: f.run, Region: "us-east-1", Cluster: "shop", App: "shop", Kubeconfig: "/tmp/kc", Log: log}, log
}

func resolve(t *testing.T, id string, params map[string]string) *Resolved {
	t.Helper()
	params["service"] = map[bool]string{true: "fn", false: "api"}[strings.HasPrefix(id, "lambda")]
	app := ecsApp
	if strings.HasPrefix(id, "k8s") {
		app = App{Name: "shop", Cloud: "aws", Environment: "dev", Services: map[string]string{"api": "kubernetes"}}
	}
	r, err := catalogue(t).Check(app, Proposal{RunbookID: id, Params: params})
	if err != nil {
		t.Fatal(err)
	}
	return r
}

func TestScaleServiceIsIdempotentAndLogged(t *testing.T) {
	f := (&fakeCLI{}).
		once("describe-services", svcJSON(0, 0, "shop-api:3")). // prepare
		once("describe-services", svcJSON(0, 0, "shop-api:3")). // apply re-check
		on("update-service", `2`).
		on("wait services-stable", "")
	e, log := newExec(f)
	steps, err := Prepare(context.Background(), e, resolve(t, "ecs-scale-service", map[string]string{"count": "2"}))
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(steps[0].Description, "from 0 to 2") {
		t.Fatalf("description = %q", steps[0].Description)
	}
	res, err := Execute(context.Background(), e, steps)
	if err != nil || res[0].Status != "ok" || res[1].Status != "ok" {
		t.Fatalf("execute: %v %+v", err, res)
	}
	m := f.mutations()
	if len(m) != 1 || !strings.Contains(m[0], "--desired-count 2") || !strings.Contains(m[0], "--cluster shop") || !strings.Contains(m[0], "--region us-east-1") {
		t.Fatalf("mutations = %v", m)
	}
	if !strings.Contains(log.String(), "$ aws ecs update-service --cluster shop --service api --desired-count 2") {
		t.Fatalf("the exact command must be logged:\n%s", log)
	}

	// Already at the target: no change is made.
	f2 := (&fakeCLI{}).on("describe-services", svcJSON(2, 2, "shop-api:3")).on("wait services-stable", "")
	e2, _ := newExec(f2)
	steps, _ = Prepare(context.Background(), e2, resolve(t, "ecs-scale-service", map[string]string{"count": "2"}))
	res, err = Execute(context.Background(), e2, steps)
	if err != nil || res[0].Status != "unchanged" || len(f2.mutations()) != 0 {
		t.Fatalf("idempotent run changed something: %v %+v %v", err, res, f2.mutations())
	}
}

// runbooks.execute_profile: Prepare (shown for approval) reads with Env; Execute (the approved
// change, its re-check and its wait) runs with ExecuteEnv; reads after Execute use Env again.
func TestExecuteEnvOnlyDuringExecute(t *testing.T) {
	f := (&fakeCLI{}).
		once("describe-services", svcJSON(0, 0, "shop-api:3")).
		once("describe-services", svcJSON(0, 0, "shop-api:3")).
		on("describe-services", svcJSON(2, 2, "shop-api:3")).
		on("update-service", `2`).
		on("wait services-stable", "")
	type call struct{ line, profile string }
	var calls []call
	run := func(ctx context.Context, c execx.Cmd) (execx.Result, error) {
		prof := ""
		for _, kv := range c.Env {
			if p, ok := strings.CutPrefix(kv, "AWS_PROFILE="); ok {
				prof = p
			}
		}
		calls = append(calls, call{c.Name + " " + strings.Join(c.Args, " "), prof})
		return f.run(ctx, c)
	}
	e, log := newExec(f)
	e.Run = run
	e.Env = []string{"AWS_REGION=us-east-1", "AWS_PROFILE=triage-read"}
	e.ExecuteEnv = []string{"AWS_REGION=us-east-1", "AWS_PROFILE=triage-runbook"}
	steps, err := Prepare(context.Background(), e, resolve(t, "ecs-scale-service", map[string]string{"count": "2"}))
	if err != nil {
		t.Fatal(err)
	}
	if len(calls) != 1 || calls[0].profile != "triage-read" {
		t.Fatalf("prepare must read with the read profile: %+v", calls)
	}
	calls = nil
	if _, err := Execute(context.Background(), e, steps); err != nil {
		t.Fatal(err)
	}
	var sawUpdate bool
	for _, c := range calls {
		if c.profile != "triage-runbook" {
			t.Errorf("execute ran %q with profile %q, want triage-runbook", c.line, c.profile)
		}
		sawUpdate = sawUpdate || strings.Contains(c.line, "update-service")
	}
	if !sawUpdate {
		t.Fatalf("no update-service ran: %+v", calls)
	}
	if !strings.Contains(log.String(), "# executing with AWS profile triage-runbook (runbooks.execute_profile)") {
		t.Errorf("actions.log must name the execute profile:\n%s", log)
	}
	calls = nil
	if _, err := e.ecsService(context.Background(), "api"); err != nil {
		t.Fatal(err)
	}
	if len(calls) != 1 || calls[0].profile != "triage-read" {
		t.Fatalf("reads after Execute must use the read profile again: %+v", calls)
	}

	// No ExecuteEnv (default): Execute uses Env.
	f2 := (&fakeCLI{}).on("describe-services", svcJSON(0, 0, "shop-api:3")).on("update-service", `2`).on("wait services-stable", "")
	e2, _ := newExec(f2)
	calls = nil
	f = f2
	e2.Run = run
	e2.Env = []string{"AWS_PROFILE=triage-read"}
	steps, _ = Prepare(context.Background(), e2, resolve(t, "ecs-scale-service", map[string]string{"count": "2"}))
	if _, err := Execute(context.Background(), e2, steps); err != nil {
		t.Fatal(err)
	}
	for _, c := range calls {
		if c.profile != "triage-read" {
			t.Errorf("without execute_profile %q ran with %q", c.line, c.profile)
		}
	}
}

// Review finding 14 Dec 2026: a scale is approved "from X to N"; when the live desired count is
// no longer X at apply time, the change is not what was approved and is refused.
func TestScaleServiceRefusesWhenCountMovedSinceApproval(t *testing.T) {
	f := (&fakeCLI{}).
		once("describe-services", svcJSON(1, 1, "shop-api:3")). // prepare: from 1
		once("describe-services", svcJSON(3, 3, "shop-api:3")). // apply: someone scaled to 3
		on("update-service", `2`)
	e, _ := newExec(f)
	steps, err := Prepare(context.Background(), e, resolve(t, "ecs-scale-service", map[string]string{"count": "2"}))
	if err != nil {
		t.Fatal(err)
	}
	res, err := Execute(context.Background(), e, steps)
	if err == nil || res[0].Status != "failed" || res[1].Status != "not-run" || len(f.mutations()) != 0 ||
		!strings.Contains(res[0].Detail+err.Error(), "since approval") {
		t.Fatalf("a moved desired count must not be changed: %v %+v %v", err, res, f.mutations())
	}
}

func TestK8sScaleRefusesWhenReplicasMovedSinceApproval(t *testing.T) {
	f := (&fakeCLI{}).
		once("jsonpath={.spec.replicas}", "1"). // prepare: from 1
		once("jsonpath={.spec.replicas}", "4"). // apply: someone scaled to 4
		on("scale deployment/api --replicas=2", "scaled")
	e, _ := newExec(f)
	steps, err := Prepare(context.Background(), e, resolve(t, "k8s-scale-deployment", map[string]string{"replicas": "2"}))
	if err != nil {
		t.Fatal(err)
	}
	res, err := Execute(context.Background(), e, steps)
	if err == nil || res[0].Status != "failed" || res[1].Status != "not-run" || len(f.mutations()) != 0 ||
		!strings.Contains(res[0].Detail+err.Error(), "since approval") {
		t.Fatalf("moved replicas must not be changed: %v %+v %v", err, res, f.mutations())
	}
}

func TestRollbackPicksPreviousActiveRevisionOfSameFamily(t *testing.T) {
	list := `{"taskDefinitionArns":["arn:aws:ecs:r:a:task-definition/shop-api-worker:9","arn:aws:ecs:r:a:task-definition/shop-api:7",
		"arn:aws:ecs:r:a:task-definition/shop-api:5","arn:aws:ecs:r:a:task-definition/shop-api:4"]}`
	f := (&fakeCLI{}).
		once("describe-services", svcJSON(1, 0, "shop-api:7")).
		once("describe-services", svcJSON(1, 0, "shop-api:7")).
		on("list-task-definitions", list).
		on("update-service", `"x"`).
		on("wait services-stable", "")
	e, _ := newExec(f)
	steps, err := Prepare(context.Background(), e, resolve(t, "ecs-rollback-task-definition", map[string]string{}))
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(steps[0].Description, "from shop-api:7 to shop-api:5") {
		t.Fatalf("description = %q", steps[0].Description)
	}
	if _, err := Execute(context.Background(), e, steps); err != nil {
		t.Fatal(err)
	}
	if m := f.mutations(); len(m) != 1 || !strings.Contains(m[0], "--task-definition arn:aws:ecs:r:a:task-definition/shop-api:5 ") {
		t.Fatalf("mutations = %v", m)
	}
}

func TestRollbackRefusesWhenServiceMovedSinceApproval(t *testing.T) {
	f := (&fakeCLI{}).
		once("describe-services", svcJSON(1, 0, "shop-api:7")).
		once("describe-services", svcJSON(1, 0, "shop-api:8")).
		on("list-task-definitions", `{"taskDefinitionArns":["arn:aws:ecs:r:a:task-definition/shop-api:6"]}`)
	e, _ := newExec(f)
	steps, err := Prepare(context.Background(), e, resolve(t, "ecs-rollback-task-definition", map[string]string{}))
	if err != nil {
		t.Fatal(err)
	}
	res, err := Execute(context.Background(), e, steps)
	if err == nil || res[0].Status != "failed" || res[1].Status != "not-run" || len(f.mutations()) != 0 {
		t.Fatalf("a changed service must not be rolled back: %v %+v", err, res)
	}
}

func TestRollbackWithoutPreviousRevisionFailsBeforeApproval(t *testing.T) {
	f := (&fakeCLI{}).on("describe-services", svcJSON(1, 0, "shop-api:1")).
		on("list-task-definitions", `{"taskDefinitionArns":["arn:aws:ecs:r:a:task-definition/shop-api:1"]}`)
	e, _ := newExec(f)
	if _, err := Prepare(context.Background(), e, resolve(t, "ecs-rollback-task-definition", map[string]string{})); err == nil || !strings.Contains(err.Error(), "no ACTIVE revision") {
		t.Fatalf("err = %v", err)
	}
}

const taskDef = `{"taskDefinition":{"taskDefinitionArn":"arn:aws:ecs:r:a:task-definition/shop-api:3","family":"shop-api","revision":3,
"status":"ACTIVE","cpu":"256","memory":"512","requiresCompatibilities":["FARGATE"],"networkMode":"awsvpc",
"containerDefinitions":[{"name":"api","image":"img","memory":512,"memoryReservation":256}],"registeredAt":"x"},"tags":[{"key":"app","value":"shop"}]}`

func TestRaiseMemoryLimits(t *testing.T) {
	cases := []struct {
		mem  string
		want string
	}{
		{"1024", ""},
		{"512", "not above the current 512"},
		{"2048", "more than 2x the current 512"},
	}
	for _, c := range cases {
		f := (&fakeCLI{}).on("describe-services", svcJSON(1, 1, "shop-api:3")).on("describe-task-definition", taskDef)
		e, _ := newExec(f)
		_, err := Prepare(context.Background(), e, resolve(t, "ecs-raise-memory", map[string]string{"memory_mib": c.mem}))
		if (c.want == "") != (err == nil) || (err != nil && !strings.Contains(err.Error(), c.want)) {
			t.Errorf("memory %s: err = %v, want %q", c.mem, err, c.want)
		}
	}
	if !FargateMemoryValid(256, 1024) || FargateMemoryValid(256, 1536) || !FargateMemoryValid(512, 3072) || FargateMemoryValid(1024, 1024) {
		t.Error("Fargate memory table is wrong")
	}
}

func TestRaiseMemoryRegistersScaledRevision(t *testing.T) {
	f := (&fakeCLI{}).
		on("describe-services", svcJSON(1, 0, "shop-api:3")).
		on("describe-task-definition", taskDef).
		on("register-task-definition", `"arn:aws:ecs:r:a:task-definition/shop-api:4"`).
		on("update-service", `"x"`).
		on("wait services-stable", "")
	e, _ := newExec(f)
	steps, err := Prepare(context.Background(), e, resolve(t, "ecs-raise-memory", map[string]string{"memory_mib": "1024"}))
	if err != nil {
		t.Fatal(err)
	}
	res, err := Execute(context.Background(), e, steps)
	if err != nil || !strings.Contains(res[0].Detail, "shop-api:4") {
		t.Fatalf("%v %+v", err, res)
	}
	if len(f.files) != 1 {
		t.Fatalf("register input not captured: %v", f.calls)
	}
	var in map[string]any
	if err := json.Unmarshal([]byte(f.files[0]), &in); err != nil {
		t.Fatal(err)
	}
	cd := in["containerDefinitions"].([]any)[0].(map[string]any)
	if in["memory"] != "1024" || cd["memory"] != float64(1024) || in["family"] != "shop-api" || in["tags"] == nil {
		t.Fatalf("register input = %v", in)
	}
	for _, k := range []string{"taskDefinitionArn", "revision", "status", "registeredAt"} {
		if _, ok := in[k]; ok {
			t.Errorf("read-only field %s must not be sent to register-task-definition", k)
		}
	}
	m := f.mutations()
	if len(m) != 2 || !strings.Contains(m[1], "--task-definition arn:aws:ecs:r:a:task-definition/shop-api:4") {
		t.Fatalf("mutations = %v", m)
	}
}

func TestWaitFailureIsAWarning(t *testing.T) {
	f := (&fakeCLI{}).on("describe-services", svcJSON(1, 1, "shop-api:3")).on("update-service", `"api"`).fail("wait services-stable")
	e, _ := newExec(f)
	steps, _ := Prepare(context.Background(), e, resolve(t, "ecs-restart-service", map[string]string{}))
	res, err := Execute(context.Background(), e, steps)
	if err != nil || res[0].Status != "ok" || res[1].Status != "warning" {
		t.Fatalf("%v %+v", err, res)
	}
	if !strings.Contains(f.mutations()[0], "--force-new-deployment") {
		t.Fatal(f.calls)
	}
}

func TestKubernetesActions(t *testing.T) {
	f := (&fakeCLI{}).
		on("jsonpath={.spec.replicas}", "0").
		on("scale deployment/api --replicas=2", "scaled").
		on("rollout status", "ok")
	e, _ := newExec(f)
	steps, err := Prepare(context.Background(), e, resolve(t, "k8s-scale-deployment", map[string]string{"replicas": "2"}))
	if err != nil {
		t.Fatal(err)
	}
	if _, err := Execute(context.Background(), e, steps); err != nil {
		t.Fatal(err)
	}
	if m := f.mutations(); len(m) != 1 || !strings.HasPrefix(m[0], "kubectl --kubeconfig /tmp/kc scale") {
		t.Fatalf("mutations = %v", m)
	}

	undo := (&fakeCLI{}).on("revision}", "1")
	e2, _ := newExec(undo)
	if _, err := Prepare(context.Background(), e2, resolve(t, "k8s-rollback-deployment", map[string]string{})); err == nil {
		t.Fatal("undo without a previous revision must fail before approval")
	}

	e3, _ := newExec(&fakeCLI{})
	e3.Kubeconfig = ""
	if _, err := Prepare(context.Background(), e3, resolve(t, "k8s-rollout-restart", map[string]string{})); err == nil || !strings.Contains(err.Error(), "kubeconfig") {
		t.Fatalf("err = %v", err)
	}
}

func TestLambdaActions(t *testing.T) {
	f := (&fakeCLI{}).
		fail("--function-name shop-fn").
		on("get-function-configuration --function-name fn", `{"FunctionName":"fn","Timeout":3,"MemorySize":128}`).
		on("update-function-configuration", "30").
		on("wait function-updated-v2", "")
	e, _ := newExec(f)
	steps, err := Prepare(context.Background(), e, resolve(t, "lambda-raise-timeout", map[string]string{"timeout_seconds": "30"}))
	if err != nil {
		t.Fatal(err)
	}
	if _, err := Execute(context.Background(), e, steps); err != nil {
		t.Fatal(err)
	}
	if m := f.mutations(); len(m) != 1 || !strings.Contains(m[0], "--function-name fn --timeout 30") {
		t.Fatalf("mutations = %v", m)
	}
	f2 := (&fakeCLI{}).on("get-function-configuration", `{"FunctionName":"shop-fn","Timeout":3,"MemorySize":128}`)
	e2, _ := newExec(f2)
	if _, err := Prepare(context.Background(), e2, resolve(t, "lambda-raise-memory", map[string]string{"memory_mb": "512"})); err == nil || !strings.Contains(err.Error(), "more than 2x") {
		t.Fatalf("err = %v", err)
	}
}

func TestFaultScenarios(t *testing.T) {
	f := (&fakeCLI{}).
		on("describe-services", svcJSON(1, 1, "shop-api:3")).
		on("describe-task-definition", taskDef).
		on("register-task-definition", `"arn:aws:ecs:r:a:task-definition/shop-api:4"`).
		on("update-service", `"x"`)
	e, _ := newExec(f)
	steps, err := PrepareFault(context.Background(), e, GetScenario("ecs-bad-memory"), "api")
	if err != nil {
		t.Fatal(err)
	}
	if _, err := Execute(context.Background(), e, steps); err != nil {
		t.Fatal(err)
	}
	var in map[string]any
	_ = json.Unmarshal([]byte(f.files[0]), &in)
	cd := in["containerDefinitions"].([]any)[0].(map[string]any)
	if cd["memory"] != float64(FaultMemoryMiB) || cd["memoryReservation"] != nil {
		t.Fatalf("fault revision = %v", cd)
	}
	stop := (&fakeCLI{}).on("describe-services", svcJSON(2, 2, "shop-api:3")).
		on("list-tasks", `{"taskArns":["t1","t2"]}`).on("stop-task", `"STOPPED"`)
	e2, _ := newExec(stop)
	steps, _ = PrepareFault(context.Background(), e2, GetScenario("ecs-stop-tasks"), "api")
	if res, err := Execute(context.Background(), e2, steps); err != nil || len(stop.mutations()) != 2 || !strings.Contains(res[0].Detail, "stopped 2") {
		t.Fatalf("%v %v", err, stop.calls)
	}
	if GetScenario("rm-rf") != nil || len(ScenarioNames()) != 7 {
		t.Fatal("scenario table")
	}
	// Fault actions are not runbook actions.
	for _, n := range ActionNames() {
		if strings.HasPrefix(n, "fault") {
			t.Fatalf("fault action %s is available to runbooks", n)
		}
	}
}

func resolveLLM(t *testing.T, id string, params map[string]string) *Resolved {
	t.Helper()
	r, err := catalogue(t).Check(llmApp, Proposal{RunbookID: id, Params: params})
	if err != nil {
		t.Fatal(err)
	}
	return r
}

const gatewayTD = `{"taskDefinition":{"taskDefinitionArn":"arn:aws:ecs:r:a:task-definition/chat-gateway:3","family":"chat-gateway","revision":3,
"status":"ACTIVE","cpu":"512","memory":"1024","requiresCompatibilities":["FARGATE"],"networkMode":"awsvpc",
"containerDefinitions":[{"name":"gateway","image":"litellm","memory":1024,
"environment":[{"name":"LLM_PRIMARY_ROUTE","value":"local"},{"name":"LITELLM_LOG","value":"INFO"}],
"secrets":[{"name":"HOSTED_API_KEY","valueFrom":"arn:aws:ssm:r:a:parameter/k"}]}]},"tags":[{"key":"app","value":"chat"}]}`

func TestSwitchToHostedChangesOnlyTheRouteVariable(t *testing.T) {
	f := (&fakeCLI{}).
		on("describe-services", svcJSON(1, 1, "chat-gateway:3")).
		on("describe-task-definition", gatewayTD).
		on("register-task-definition", `"arn:aws:ecs:r:a:task-definition/chat-gateway:4"`).
		on("update-service", `"x"`).
		on("wait services-stable", "")
	e, log := newExec(f)
	steps, err := Prepare(context.Background(), e, resolveLLM(t, "llm-switch-to-hosted", map[string]string{"service": "gateway", "variable": "LLM_PRIMARY_ROUTE"}))
	if err != nil {
		t.Fatal(err)
	}
	// Dry-run plan: what the approver sees, before anything changes.
	if d := steps[0].Description; !strings.Contains(d, "chat-gateway:3 with LLM_PRIMARY_ROUTE local -> hosted in container gateway") || !strings.Contains(d, "nothing else changed") {
		t.Fatalf("description = %q", d)
	}
	if len(f.mutations()) != 0 {
		t.Fatalf("prepare must only read: %v", f.mutations())
	}
	res, err := Execute(context.Background(), e, steps)
	if err != nil || res[0].Status != "ok" || !strings.Contains(res[0].Detail, "chat-gateway:4") {
		t.Fatalf("%v %+v", err, res)
	}
	var in map[string]any
	if err := json.Unmarshal([]byte(f.files[0]), &in); err != nil {
		t.Fatal(err)
	}
	cd := in["containerDefinitions"].([]any)[0].(map[string]any)
	env := map[string]string{}
	for _, kv := range cd["environment"].([]any) {
		m := kv.(map[string]any)
		env[m["name"].(string)] = m["value"].(string)
	}
	if len(env) != 2 || env["LLM_PRIMARY_ROUTE"] != "hosted" || env["LITELLM_LOG"] != "INFO" || cd["secrets"] == nil || in["cpu"] != "512" {
		t.Fatalf("register input = %v", in)
	}
	m := f.mutations()
	if len(m) != 2 || !strings.Contains(m[1], "--task-definition arn:aws:ecs:r:a:task-definition/chat-gateway:4") {
		t.Fatalf("mutations = %v", m)
	}
	if strings.Contains(log.String(), "HOSTED_API_KEY") || strings.Contains(log.String(), "LITELLM_LOG") {
		t.Fatalf("actions.log must record the change, not the task definition:\n%s", log)
	}
}

func TestSwitchRouteIsIdempotentAndReversible(t *testing.T) {
	// Already hosted: switch-to-hosted changes nothing.
	hosted := strings.Replace(gatewayTD, `"value":"local"`, `"value":"hosted"`, 1)
	f := (&fakeCLI{}).on("describe-services", svcJSON(1, 1, "chat-gateway:4")).on("describe-task-definition", hosted).on("wait services-stable", "")
	e, _ := newExec(f)
	steps, err := Prepare(context.Background(), e, resolveLLM(t, "llm-switch-to-hosted", map[string]string{"service": "gateway", "variable": "LLM_PRIMARY_ROUTE"}))
	if err != nil || !strings.Contains(steps[0].Description, "already hosted") {
		t.Fatalf("%v %v", err, steps)
	}
	res, err := Execute(context.Background(), e, steps)
	if err != nil || res[0].Status != "unchanged" || len(f.mutations()) != 0 {
		t.Fatalf("%v %+v %v", err, res, f.mutations())
	}
	// switch-to-local reverses it.
	f2 := (&fakeCLI{}).on("describe-services", svcJSON(1, 1, "chat-gateway:4")).on("describe-task-definition", hosted).
		on("register-task-definition", `"arn:aws:ecs:r:a:task-definition/chat-gateway:5"`).on("update-service", `"x"`).on("wait services-stable", "")
	e2, _ := newExec(f2)
	steps, err = Prepare(context.Background(), e2, resolveLLM(t, "llm-switch-to-local", map[string]string{"service": "gateway", "variable": "LLM_PRIMARY_ROUTE"}))
	if err != nil || !strings.Contains(steps[0].Description, "LLM_PRIMARY_ROUTE hosted -> local") {
		t.Fatalf("%v %v", err, steps)
	}
	if _, err := Execute(context.Background(), e2, steps); err != nil || !strings.Contains(f2.files[0], `"value":"local"`) {
		t.Fatalf("%v %v", err, f2.files)
	}
	// An unset variable is added to the only container.
	unset := strings.Replace(gatewayTD, `{"name":"LLM_PRIMARY_ROUTE","value":"local"},`, "", 1)
	f3 := (&fakeCLI{}).on("describe-services", svcJSON(1, 1, "chat-gateway:3")).on("describe-task-definition", unset)
	e3, _ := newExec(f3)
	steps, err = Prepare(context.Background(), e3, resolveLLM(t, "llm-switch-to-hosted", map[string]string{"service": "gateway", "variable": "LLM_FALLBACK_ROUTE"}))
	if err != nil || !strings.Contains(steps[0].Description, "LLM_FALLBACK_ROUTE unset -> hosted") {
		t.Fatalf("%v %v", err, steps)
	}
}

func TestSetEnvRefusals(t *testing.T) {
	prep := func(td string) error {
		f := (&fakeCLI{}).on("describe-services", svcJSON(1, 1, "chat-gateway:3")).on("describe-task-definition", td)
		e, _ := newExec(f)
		_, err := Prepare(context.Background(), e, resolveLLM(t, "llm-switch-to-hosted", map[string]string{"service": "gateway", "variable": "LLM_PRIMARY_ROUTE"}))
		return err
	}
	secret := strings.Replace(gatewayTD, `"HOSTED_API_KEY"`, `"LLM_PRIMARY_ROUTE"`, 1)
	secret = strings.Replace(secret, `{"name":"LLM_PRIMARY_ROUTE","value":"local"},`, "", 1)
	if err := prep(secret); err == nil || !strings.Contains(err.Error(), "as a secret") {
		t.Errorf("secret: %v", err)
	}
	two := `{"taskDefinition":{"family":"chat-gateway","cpu":"512","memory":"1024","requiresCompatibilities":["FARGATE"],
"containerDefinitions":[{"name":"proxy","image":"envoy"},{"name":"sidecar","image":"otel"}]},"tags":[]}`
	if err := prep(two); err == nil || !strings.Contains(err.Error(), "refusing to guess") {
		t.Errorf("ambiguous containers: %v", err)
	}
	// With several containers, the one named like the service is the target.
	named := strings.Replace(two, `"name":"proxy"`, `"name":"gateway"`, 1)
	if err := prep(named); err != nil {
		t.Errorf("named container: %v", err)
	}
	// The action re-checks its allowlist even if called with values a runbook could not hold.
	e, _ := newExec(&fakeCLI{})
	if _, _, err := ecsSetEnv(context.Background(), e, "gateway", nil, func(n string) string {
		return map[string]string{"name": "PATH", "value": "hosted"}[n]
	}); err == nil || !strings.Contains(err.Error(), "not allowlisted") {
		t.Errorf("allowlist: %v", err)
	}
	if _, _, err := ecsSetEnv(context.Background(), e, "gateway", nil, func(n string) string {
		return map[string]string{"name": "LLM_PRIMARY_ROUTE", "value": "http://evil"}[n]
	}); err == nil || !strings.Contains(err.Error(), "not allowed") {
		t.Errorf("value enum: %v", err)
	}
}

func TestSetEnvRefusesWhenServiceMovedSinceApproval(t *testing.T) {
	f := (&fakeCLI{}).
		once("describe-services", svcJSON(1, 1, "chat-gateway:3")).
		once("describe-services", svcJSON(1, 1, "chat-gateway:9")).
		on("describe-task-definition", gatewayTD)
	e, _ := newExec(f)
	steps, err := Prepare(context.Background(), e, resolveLLM(t, "llm-switch-to-hosted", map[string]string{"service": "gateway", "variable": "LLM_PRIMARY_ROUTE"}))
	if err != nil {
		t.Fatal(err)
	}
	res, err := Execute(context.Background(), e, steps)
	if err == nil || res[0].Status != "failed" || len(f.mutations()) != 0 {
		t.Fatalf("%v %+v %v", err, res, f.mutations())
	}
}

func TestLLMRestartAndScalePlans(t *testing.T) {
	f := (&fakeCLI{}).on("describe-services", svcJSON(1, 1, "chat-model:2")).on("update-service", `"model"`).on("wait services-stable", "")
	e, _ := newExec(f)
	steps, err := Prepare(context.Background(), e, resolveLLM(t, "llm-restart-model", map[string]string{"service": "model"}))
	if err != nil || len(steps) != 2 || !strings.Contains(steps[0].Description, "force a new deployment of ECS service model") || !strings.Contains(steps[1].Description, "600s") {
		t.Fatalf("%v %+v", err, steps)
	}
	if _, err := Execute(context.Background(), e, steps); err != nil || !strings.Contains(f.mutations()[0], "--service model --force-new-deployment") {
		t.Fatalf("%v %v", err, f.calls)
	}
	g := (&fakeCLI{}).on("describe-services", svcJSON(1, 1, "chat-gateway:3")).on("update-service", `3`).on("wait services-stable", "")
	e2, _ := newExec(g)
	steps, err = Prepare(context.Background(), e2, resolveLLM(t, "llm-scale-gateway", map[string]string{"service": "gateway", "count": "3"}))
	if err != nil || !strings.Contains(steps[0].Description, "ECS service gateway from 1 to 3") {
		t.Fatalf("%v %+v", err, steps)
	}
	if _, err := Execute(context.Background(), e2, steps); err != nil || !strings.Contains(g.mutations()[0], "--service gateway --desired-count 3") {
		t.Fatalf("%v %v", err, g.calls)
	}
}

const modelTD = `{"taskDefinition":{"family":"chat-model","cpu":"2048","memory":"4096","requiresCompatibilities":["FARGATE"],"networkMode":"awsvpc",
"containerDefinitions":[{"name":"model","image":"llama.cpp:server","cpu":2048,"memory":4096,"memoryReservation":2048,
"environment":[{"name":"LLAMA_ARG_MODEL","value":"/models/m.gguf"}]}]},"tags":[]}`

func TestModelFaultScenarios(t *testing.T) {
	cli := func() *fakeCLI {
		return (&fakeCLI{}).on("describe-services", svcJSON(1, 1, "chat-model:2")).on("describe-task-definition", modelTD).
			on("register-task-definition", `"arn:aws:ecs:r:a:task-definition/chat-model:3"`).on("update-service", `0`)
	}
	// Only model server services can be broken by the model scenarios.
	for _, n := range []string{"model-down", "model-oom", "model-slow"} {
		e, _ := newExec(cli())
		if _, err := PrepareFault(context.Background(), e, GetScenario(n), "api"); err == nil || !strings.Contains(err.Error(), "only breaks a model server") {
			t.Errorf("%s on api: %v", n, err)
		}
		if s := GetScenario(n); s.Runtime != "serverless-container" || s.Heals == "" {
			t.Errorf("%s: %+v", n, s)
		}
	}

	f := cli()
	e, _ := newExec(f)
	steps, err := PrepareFault(context.Background(), e, GetScenario("model-down"), "model")
	if err != nil || !strings.Contains(steps[0].Description, "[demo fault] set desired count of ECS service model from 1 to 0") {
		t.Fatalf("%v %+v", err, steps)
	}
	if _, err := Execute(context.Background(), e, steps); err != nil || !strings.Contains(f.mutations()[0], "--desired-count 0") {
		t.Fatalf("%v %v", err, f.calls)
	}

	f = cli()
	e, _ = newExec(f)
	steps, err = PrepareFault(context.Background(), e, GetScenario("model-oom"), "model")
	if err != nil || !strings.Contains(steps[0].Description, "256 MiB container memory limit") {
		t.Fatalf("%v %+v", err, steps)
	}
	if _, err := Execute(context.Background(), e, steps); err != nil {
		t.Fatal(err)
	}
	var in map[string]any
	_ = json.Unmarshal([]byte(f.files[0]), &in)
	cd := in["containerDefinitions"].([]any)[0].(map[string]any)
	if cd["memory"] != float64(ModelFaultMemoryMiB) || cd["memoryReservation"] != nil || in["memory"] != "4096" {
		t.Fatalf("model-oom revision = %v", in)
	}

	f = cli()
	e, _ = newExec(f)
	steps, err = PrepareFault(context.Background(), e, GetScenario("model-slow"), "model")
	if err != nil || !strings.Contains(steps[0].Description, "task CPU 2048 -> 512 units and LLAMA_ARG_THREADS unset -> 1 in container model") {
		t.Fatalf("%v %+v", err, steps)
	}
	if _, err := Execute(context.Background(), e, steps); err != nil {
		t.Fatal(err)
	}
	in = nil
	_ = json.Unmarshal([]byte(f.files[0]), &in)
	cd = in["containerDefinitions"].([]any)[0].(map[string]any)
	if in["cpu"] != "512" || in["memory"] != "4096" || cd["cpu"] != float64(512) || !strings.Contains(f.files[0], `{"name":"LLAMA_ARG_THREADS","value":"1"}`) ||
		!strings.Contains(f.files[0], "LLAMA_ARG_MODEL") {
		t.Fatalf("model-slow revision = %v", in)
	}
	if !FargateMemoryValid(512, 4096) || MinFargateCPU(4096) != 512 || MinFargateCPU(512) != 256 || MinFargateCPU(16384) != 2048 || MinFargateCPU(3000) != 0 {
		t.Error("MinFargateCPU table")
	}

	// Already at the minimum CPU with one thread: nothing to slow down.
	slow := strings.Replace(strings.Replace(modelTD, `"cpu":"2048"`, `"cpu":"512"`, 1), `"environment":[`, `"environment":[{"name":"LLAMA_ARG_THREADS","value":"1"},`, 1)
	f = (&fakeCLI{}).on("describe-services", svcJSON(1, 1, "chat-model:3")).on("describe-task-definition", slow)
	e, _ = newExec(f)
	if _, err := PrepareFault(context.Background(), e, GetScenario("model-slow"), "model"); err == nil || !strings.Contains(err.Error(), "nothing to slow down") {
		t.Fatalf("err = %v", err)
	}
}

// 14 Dec final drill 3: the newest older ACTIVE revision (:9) was drill 2's slow revision, which an
// approved rollback had already moved the service away from. The rollback must skip it and land on :8.
func TestRollbackSkipsRevisionsRolledBackFromEarlier(t *testing.T) {
	list := `{"taskDefinitionArns":["arn:aws:ecs:r:a:task-definition/shop-api:10","arn:aws:ecs:r:a:task-definition/shop-api:9",
		"arn:aws:ecs:r:a:task-definition/shop-api:8","arn:aws:ecs:r:a:task-definition/shop-api:4"]}`
	f := (&fakeCLI{}).
		once("describe-services", svcJSON(1, 0, "shop-api:10")).
		once("describe-services", svcJSON(1, 0, "shop-api:10")).
		on("list-task-definitions", list).
		on("update-service", `"x"`).
		on("wait services-stable", "")
	e, _ := newExec(f)
	e.RolledBackFrom = map[string]bool{"shop-api:9": true, "other:3": true}
	steps, err := Prepare(context.Background(), e, resolve(t, "ecs-rollback-task-definition", map[string]string{}))
	if err != nil {
		t.Fatal(err)
	}
	if d := steps[0].Description; !strings.Contains(d, "from shop-api:10 to shop-api:8") || !strings.Contains(d, "skips shop-api:9") {
		t.Fatalf("description = %q", d)
	}
	if _, err := Execute(context.Background(), e, steps); err != nil {
		t.Fatal(err)
	}
	if m := f.mutations(); len(m) != 1 || !strings.Contains(m[0], "--task-definition arn:aws:ecs:r:a:task-definition/shop-api:8 ") {
		t.Fatalf("mutations = %v", m)
	}
}

func TestRollbackFailsWhenOnlyRolledBackRevisionsRemain(t *testing.T) {
	f := (&fakeCLI{}).on("describe-services", svcJSON(1, 0, "shop-api:10")).
		on("list-task-definitions", `{"taskDefinitionArns":["arn:aws:ecs:r:a:task-definition/shop-api:9"]}`)
	e, _ := newExec(f)
	e.RolledBackFrom = map[string]bool{"shop-api:9": true}
	if _, err := Prepare(context.Background(), e, resolve(t, "ecs-rollback-task-definition", map[string]string{})); err == nil || !strings.Contains(err.Error(), "skipped, rolled back from earlier: [shop-api:9]") {
		t.Fatalf("err = %v", err)
	}
}

func TestRolledBackFromReadsOnlySuccessfulRollbackSteps(t *testing.T) {
	dir := t.TempDir()
	write := func(name, body string) {
		t.Helper()
		if err := os.MkdirAll(filepath.Join(dir, name), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(filepath.Join(dir, name, "result.json"), []byte(body), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	write("triage-1", `{"steps":[{"action":"ecs.rollback_task_definition","status":"ok","detail":"m:9 -> m:8"},{"action":"ecs.wait_stable","status":"ok","detail":"stable"}]}`)
	write("triage-2", `{"steps":[{"action":"ecs.rollback_task_definition","status":"failed","detail":"m:7 -> m:6"}]}`)
	write("triage-3", `{"steps":[{"action":"ecs.set_desired_count","status":"ok","detail":"desired count 0 -> 1"}]}`)
	write("triage-4", `not json`)
	write("fault-5", `{"steps":[{"action":"ecs.rollback_task_definition","status":"ok","detail":"m:5 -> m:4"}]}`)
	got := RolledBackFrom(dir)
	if len(got) != 1 || !got["m:9"] {
		t.Fatalf("RolledBackFrom = %v", got)
	}
	if len(RolledBackFrom(filepath.Join(dir, "missing"))) != 0 {
		t.Fatal("a missing runs dir must give an empty set")
	}
}
