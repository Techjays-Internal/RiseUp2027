package generate

import (
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"infra-pilot/internal/spec"
)

const reqYAML = `modules:
  - module: model
    source: ecs-service
    reason: autoscaling
    values:
      autoscaling_max_count: 3
      autoscaling_cpu_target: null
      autoscaling_upstream_requests.requests_per_task: 100
    present:
      - autoscaling_upstream_requests.alb_arn
  - module: alarms
    source: cloudwatch-alarms
    reason: spend
    values:
      bedrock_spend.usd_per_hour_threshold: 0.19
      bedrock_spend.service: gateway
`

const reqOK = `module "model" {
  source                 = "MODULES/aws/ecs-service"
  autoscaling_max_count  = 3
  autoscaling_cpu_target = null
  autoscaling_upstream_requests = {
    alb_arn           = module.alb.arn
    target_group_arn  = module.alb.target_group_arn
    requests_per_task = 100
  }
}

module "alarms" {
  source = "MODULES/aws/cloudwatch-alarms"
  bedrock_spend = {
    service                = "gateway"
    usd_per_hour_threshold = 0.19
    models                 = local.bedrock_prices
  }
}
`

func loadReq(t *testing.T, y string) *Requirements {
	t.Helper()
	dir := t.TempDir()
	if err := os.WriteFile(filepath.Join(dir, RequirementsFile), []byte(y), 0o600); err != nil {
		t.Fatal(err)
	}
	r, err := LoadRequirements(dir)
	if err != nil {
		t.Fatal(err)
	}
	return r
}

func TestRequirementsMetAndMissingFile(t *testing.T) {
	if p := GuardRequirements([]byte(reqOK), loadReq(t, reqYAML)); len(p) != 0 {
		t.Fatalf("requirements are met, got %v", p)
	}
	r, err := LoadRequirements(t.TempDir())
	if err != nil || len(r.Modules) != 0 || RequirementsTask(r) != "" || GuardRequirements([]byte("not hcl {"), r) != nil {
		t.Fatalf("no file = no requirements: %v %v", r, err)
	}
}

func TestRequirementsRejectRegeneratedMainTFThatDropsThem(t *testing.T) {
	r := loadReq(t, reqYAML)
	cases := map[string]struct{ src, want string }{
		"autoscaling dropped": {strings.Replace(reqOK, "  autoscaling_max_count  = 3\n", "", 1), "set autoscaling_max_count = 3"},
		"max changed":         {strings.Replace(reqOK, "autoscaling_max_count  = 3", "autoscaling_max_count  = 5", 1), "autoscaling_max_count must be the literal 3"},
		"cpu policy back on":  {strings.Replace(reqOK, "autoscaling_cpu_target = null", "autoscaling_cpu_target = 60", 1), "autoscaling_cpu_target must be the literal null"},
		"nested target":       {strings.Replace(reqOK, "requests_per_task = 100", "requests_per_task = var.x", 1), "requests_per_task must be the literal 100"},
		"nested input gone":   {strings.Replace(reqOK, "    alb_arn           = module.alb.arn\n", "", 1), "set autoscaling_upstream_requests.alb_arn"},
		"spend alarm dropped": {strings.Replace(reqOK, "bedrock_spend", "other", 1), "set bedrock_spend.service"},
		"module removed":      {strings.Replace(reqOK, `module "alarms"`, `module "monitoring"`, 1), `module "alarms" (library cloudwatch-alarms) is required`},
		"wrong library":       {strings.Replace(reqOK, "aws/cloudwatch-alarms", "aws/cloudwatch-dashboard", 1), "must use library module cloudwatch-alarms"},
	}
	for name, c := range cases {
		p := strings.Join(GuardRequirements([]byte(c.src), r), "\n")
		if !strings.Contains(p, c.want) {
			t.Errorf("%s: want %q in problems, got:\n%s", name, c.want, p)
		}
	}
}

func TestRequirementsFileValidation(t *testing.T) {
	dir := t.TempDir()
	if err := os.WriteFile(filepath.Join(dir, RequirementsFile), []byte("modules:\n  - module: x\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	if _, err := LoadRequirements(dir); err == nil {
		t.Fatal("an entry without source and values/present must be rejected")
	}
}

func TestRequirementsReachTheGenerationTask(t *testing.T) {
	task := RequirementsTask(loadReq(t, reqYAML))
	for _, want := range []string{"Deployment requirements", `module "model"`, "autoscaling_cpu_target = null", "bedrock_spend.service = \"gateway\"", "autoscaling_upstream_requests.alb_arn must be set"} {
		if !strings.Contains(task, want) {
			t.Errorf("task missing %q:\n%s", want, task)
		}
	}
	c := projectConfig(t)
	s := &spec.Spec{App: "shop", Environment: "dev", Target: spec.Target{Cloud: "aws", Runtime: "serverless-container"}}
	p := &scripted{replies: []string{reply(t, generated{MainTF: okTF})}}
	if _, _, err := generateLoop(context.Background(), p, c, s, &fakeGrounder{}, func(context.Context, Files) ([]string, error) { return nil, nil }, task); err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(p.prompts[0], "Deployment requirements") {
		t.Error("the first generation prompt must carry the requirements")
	}
}

// Every committed deployment meets its own requirements file, so a hand edit that drops a reviewed
// setting fails here, and a regeneration would be rejected by the same guard.
func TestCommittedDeploymentsMeetTheirRequirements(t *testing.T) {
	files, _ := filepath.Glob("../../deployments/*/" + RequirementsFile)
	if len(files) == 0 {
		t.Fatal("expected at least deployments/llm-gateway-demo/requirements.yaml")
	}
	for _, f := range files {
		dir := filepath.Dir(f)
		r, err := LoadRequirements(dir)
		if err != nil {
			t.Fatal(err)
		}
		src, err := os.ReadFile(filepath.Join(dir, "terraform", "main.tf"))
		if err != nil {
			t.Fatal(err)
		}
		if p := GuardRequirements(src, r); len(p) != 0 {
			t.Errorf("%s: %v", dir, p)
		}
	}
}
