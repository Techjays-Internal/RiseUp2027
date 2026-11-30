package runbook

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"os"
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
	if GetScenario("rm-rf") != nil || len(ScenarioNames()) != 4 {
		t.Fatal("scenario table")
	}
	// Fault actions are not runbook actions.
	for _, n := range ActionNames() {
		if strings.HasPrefix(n, "fault") {
			t.Fatalf("fault action %s is available to runbooks", n)
		}
	}
}
