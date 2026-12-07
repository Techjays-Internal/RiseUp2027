package generate

import (
	"strings"
	"testing"

	"infra-pilot/internal/spec"
)

func TestGuardInventedValues(t *testing.T) {
	bad := map[string]string{
		"placeholder domain": `  domain = "app.example.com"`,
		"changeme":           `  password = "ChangeMe123"`,
		"todo":               `  # TODO: set the real bucket`,
		"email":              `  alarm_email = "ops-team` + "@" + `corp.invalid"`, // built at run time: no address in the source
	}
	for name, line := range bad {
		if errs := GuardInventedValues([]byte("module \"x\" {\n"+line+"\n}\n"), "main.tf"); len(errs) != 1 || !strings.Contains(errs[0], "main.tf line 2") {
			t.Errorf("%s: want one finding on line 2, got %v", name, errs)
		}
	}
	clean := `module "web" {
  source     = "MODULES/aws/ecs-service"
  name       = "web"
  image      = var.images["web"]
  todo_count = 0
  endpoint   = "https://${module.cdn.domain_name}"
}
`
	if errs := GuardInventedValues([]byte(clean), "main.tf"); len(errs) != 0 {
		t.Errorf("clean Terraform flagged: %v", errs)
	}
}

func TestGuardMainAllowsBundleKey(t *testing.T) {
	src := `variable "images" {
  type    = map(string)
  default = {}
}
variable "bundle_key" {
  type = string
}
`
	if errs := GuardMain([]byte(src), GuardOptions{}); len(errs) != 0 {
		t.Errorf("bundle_key must be allowed: %v", errs)
	}
	if errs := GuardMain([]byte(src+"variable \"bundle_key\" {\n  type = string\n}\n"), GuardOptions{}); len(errs) == 0 {
		t.Error("a second bundle_key must be rejected")
	}
	if errs := GuardMain([]byte(src+"variable \"admin_email\" {\n  type = string\n}\n"), GuardOptions{}); len(errs) == 0 {
		t.Error("other variables stay rejected")
	}
}

func TestGuardWorkloadsComposeHost(t *testing.T) {
	s := &spec.Spec{App: "shop", Target: spec.Target{Cloud: "aws", Runtime: "compose-host", ComposeFiles: []string{"docker-compose.yml"}},
		Services: []spec.Service{{Name: "web"}, {Name: "worker"}}}
	host := `module "host" {
  source = "MODULES/aws/ec2-compose-host"
  name   = "shop"
}
`
	if errs := GuardWorkloads([]byte(host), s); len(errs) != 0 {
		t.Errorf("the compose host named after the app is the reviewed workload: %v", errs)
	}
	extra := `module "debug" {
  source = "MODULES/aws/ec2-compose-host"
  name   = "debug-shell"
}
`
	if errs := GuardWorkloads([]byte(extra), s); len(errs) != 1 {
		t.Errorf("a second host not named after the app must be rejected: %v", errs)
	}
	s.Target.Runtime = "serverless-container"
	if errs := GuardWorkloads([]byte(host), s); len(errs) != 1 {
		t.Errorf("a compose host without runtime compose-host must be rejected: %v", errs)
	}
}
