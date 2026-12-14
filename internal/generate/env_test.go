package generate

import (
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"

	"infra-pilot/internal/config"
	"infra-pilot/internal/spec"
)

func staging(t *testing.T) config.Environment {
	e, ok := (&config.Config{}).Profile("staging")
	if !ok {
		t.Fatal("no staging profile")
	}
	return e
}

func webSpec(env string) *spec.Spec {
	return &spec.Spec{APIVersion: spec.APIVersion, App: "static-site-staging", Environment: env, Target: spec.Target{Cloud: "aws", Runtime: "function"},
		Services:   []spec.Service{{Name: "web", Runtime: "serverless-container", Image: "nginx:1.27", Port: 80, Public: true, HealthPath: "/", CPU: 256, Memory: 512, Replicas: 1}},
		Datastores: []spec.Datastore{{Name: "redis", Engine: "redis", Version: "7", Mode: "container", Image: "redis:7"}}}
}

func TestApplyProfileRaisesSpecDeterministically(t *testing.T) {
	s := webSpec("staging")
	notes := ApplyProfile(s, staging(t), true)
	sv := s.Services[0]
	if sv.Replicas != 2 || sv.CPU != 512 || sv.Memory != 1024 {
		t.Errorf("staging floor not applied: %+v", sv)
	}
	if len(s.Resources) != 1 || s.Resources[0].Kind != "cdn" || s.Resources[0].Origin != "service:web" {
		t.Errorf("public service must get a CloudFront front door: %+v", s.Resources)
	}
	if len(notes) < 3 {
		t.Errorf("every change must be explained in notes: %v", notes)
	}
	if err := s.Validate(); err != nil {
		t.Errorf("raised spec must stay valid: %v", err)
	}
	// Idempotent: applying twice changes nothing more.
	if more := ApplyProfile(s, staging(t), true); len(more) != 0 || len(s.Resources) != 1 {
		t.Errorf("second application changed the spec again: %v", more)
	}
}

func TestApplyProfileLeavesDevAndEmulatorAlone(t *testing.T) {
	s := webSpec("dev")
	dev, _ := (&config.Config{}).Profile("dev")
	if notes := ApplyProfile(s, dev, true); len(notes) != 0 || s.Services[0].Replicas != 1 || len(s.Resources) != 0 {
		t.Errorf("dev must be unchanged: %v %+v", notes, s)
	}
	e := webSpec("staging")
	ApplyProfile(e, staging(t), false)
	if len(e.Resources) != 0 {
		t.Error("no CloudFront front door on the emulator (no internet-facing load balancer there)")
	}
}

func TestFargateFloorNeverLowers(t *testing.T) {
	cases := [][4]int{{256, 512, 512, 1024}, {256, 2048, 512, 1024}, {1024, 2048, 512, 1024}, {256, 4096, 512, 1024}}
	want := [][2]int{{512, 1024}, {512, 2048}, {1024, 2048}, {512, 4096}}
	for i, c := range cases {
		gc, gm := spec.FargateFloor(c[0], c[1], c[2], c[3])
		if gc != want[i][0] || gm != want[i][1] {
			t.Errorf("FargateFloor%v = %d/%d, want %v", c, gc, gm, want[i])
		}
	}
}

func devMainTF(t *testing.T) []byte {
	_, file, _, _ := runtime.Caller(0)
	b, err := os.ReadFile(filepath.Join(filepath.Dir(file), "..", "..", "deployments", "static-site", "terraform", "main.tf"))
	if err != nil {
		t.Skip("static-site deployment not present:", err)
	}
	return b
}

func TestGuardEnvironmentDevAcceptsTodaysTerraform(t *testing.T) {
	dev, _ := (&config.Config{}).Profile("dev")
	if p := GuardEnvironment(devMainTF(t), dev, webSpec("dev"), true); len(p) != 0 {
		t.Errorf("dev must accept today's generated Terraform unchanged: %v", p)
	}
}

func TestGuardEnvironmentStagingRejectsDevShapedTerraform(t *testing.T) {
	p := strings.Join(GuardEnvironment(devMainTF(t), staging(t), webSpec("staging"), true), "\n")
	for _, want := range []string{"nat_gateway_per_az = true", "desired_count to at least 2", "cpu to at least 512", "memory to at least 1024", "cloudfront_only = true", "add a cloudfront-distribution", "autoscaling_max_count to at least 4"} {
		if !strings.Contains(p, want) {
			t.Errorf("staging guard misses %q in:\n%s", want, p)
		}
	}
}

const stagingTF = `
module "network" {
  source             = "MODULES/aws/vpc-network"
  name               = "shop-staging"
  public_subnets     = true
  nat_gateway_per_az = true
}
module "db" {
  source                = "MODULES/aws/rds-database"
  name                  = "db"
  multi_az              = true
  deletion_protection   = true
  backup_retention_days = 14
  max_allocated_storage = 100
}
module "alb" {
  source          = "MODULES/aws/alb-load-balancer"
  name            = "shop-staging-web"
  internet_facing = true
  cloudfront_only = true
  target_port     = 80
}
module "web_cdn" {
  source                        = "MODULES/aws/cloudfront-distribution"
  name                          = "shop-staging-web"
  origin_type                   = "custom"
  custom_origin_domain_name     = module.alb.dns_name
  custom_origin_protocol_policy = "http-only"
}
module "web" {
  source        = "MODULES/aws/ecs-service"
  name                  = "web"
  desired_count         = 2
  cpu                   = 512
  memory                = 1024
  autoscaling_max_count = 4
}
module "redis" {
  source        = "MODULES/aws/ecs-service"
  name          = "redis"
  desired_count = 1
}
`

func TestGuardEnvironmentStagingAcceptsCompliantTerraform(t *testing.T) {
	if p := GuardEnvironment([]byte(stagingTF), staging(t), webSpec("staging"), true); len(p) != 0 {
		t.Errorf("compliant staging Terraform rejected (container datastore redis may stay at 1): %v", p)
	}
	bad := strings.Replace(stagingTF, "multi_az              = true", "multi_az              = var.multi", 1)
	bad = strings.Replace(bad, "deletion_protection   = true", "deletion_protection   = false", 1)
	p := strings.Join(GuardEnvironment([]byte(bad), staging(t), webSpec("staging"), true), "\n")
	if !strings.Contains(p, "multi_az = true") || !strings.Contains(p, "deletion_protection = true") {
		t.Errorf("non-literal or false database protections must be rejected:\n%s", p)
	}
}

func TestEnvironmentTaskOnlyForProfilesWithRequirements(t *testing.T) {
	dev, _ := (&config.Config{}).Profile("dev")
	if EnvironmentTask("dev", dev, true) != "" {
		t.Error("dev adds nothing to the generation task (prompt unchanged)")
	}
	task := EnvironmentTask("staging", staging(t), true)
	for _, want := range []string{"## Environment profile: staging", "multi_az = true", "desired_count >= 2", "cloudfront_only = true"} {
		if !strings.Contains(task, want) {
			t.Errorf("task misses %q:\n%s", want, task)
		}
	}
	if strings.Contains(EnvironmentTask("staging", staging(t), false), "cloudfront") {
		t.Error("the emulator task must not ask for CloudFront")
	}
	if !strings.Contains(task, "autoscaling_max_count >= 4") || !strings.Contains(task, "max_allocated_storage") {
		t.Errorf("staging task must ask for ECS and storage autoscaling:\n%s", task)
	}
	emu := EnvironmentTask("staging", staging(t), false)
	if strings.Contains(emu, "autoscaling_max_count") || !strings.Contains(emu, "max_allocated_storage") {
		t.Errorf("the emulator task asks for storage autoscaling but not ECS autoscaling:\n%s", emu)
	}
}

func TestGuardEnvironmentScaling(t *testing.T) {
	cases := []struct {
		name, from, to, want string
	}{
		{"no ECS autoscaling", "  autoscaling_max_count = 4\n", "", "set autoscaling_max_count to at least 4"},
		{"max below the profile", "autoscaling_max_count = 4", "autoscaling_max_count = 3", "set autoscaling_max_count to at least 4"},
		{"max not literal", "autoscaling_max_count = 4", "autoscaling_max_count = var.max", "set autoscaling_max_count to at least 4"},
		{"min below the profile", "autoscaling_max_count = 4", "autoscaling_max_count = 4\n  autoscaling_min_count = 1", "set autoscaling_min_count (or desired_count) to at least 2"},
		{"no storage autoscaling", "  max_allocated_storage = 100\n", "", "set max_allocated_storage greater than allocated_storage (20)"},
		{"storage max not above allocated", "max_allocated_storage = 100", "max_allocated_storage = 50\n  allocated_storage     = 50", "set max_allocated_storage greater than allocated_storage (50)"},
	}
	for _, c := range cases {
		tf := strings.Replace(stagingTF, c.from, c.to, 1)
		if tf == stagingTF {
			t.Fatalf("%s: replacement did not apply", c.name)
		}
		p := strings.Join(GuardEnvironment([]byte(tf), staging(t), webSpec("staging"), true), "\n")
		if !strings.Contains(p, c.want) {
			t.Errorf("%s: want %q in:\n%s", c.name, c.want, p)
		}
		if strings.Contains(p, `module "redis"`) {
			t.Errorf("%s: container datastores do not autoscale:\n%s", c.name, p)
		}
	}
	// The emulator is exempt from ECS autoscaling, not from storage autoscaling.
	noECS := strings.Replace(stagingTF, "  autoscaling_max_count = 4\n", "", 1)
	if p := GuardEnvironment([]byte(noECS), staging(t), webSpec("staging"), false); len(p) != 0 {
		t.Errorf("emulator staging must not require ECS autoscaling: %v", p)
	}
	noStorage := strings.Replace(stagingTF, "  max_allocated_storage = 100\n", "", 1)
	if p := GuardEnvironment([]byte(noStorage), staging(t), webSpec("staging"), false); len(p) != 1 {
		t.Errorf("emulator staging still requires storage autoscaling: %v", p)
	}
}
