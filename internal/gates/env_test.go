package gates

import (
	"encoding/json"
	"fmt"
	"strings"
	"testing"

	"infra-pilot/internal/config"
)

func rc(addr, mod, typ string, after map[string]any) map[string]any {
	return map[string]any{"address": addr, "module_address": mod, "type": typ,
		"change": map[string]any{"actions": []string{"create"}, "after": after}}
}

func planOf(t *testing.T, rcs ...map[string]any) []byte {
	b, err := json.Marshal(map[string]any{"resource_changes": rcs})
	if err != nil {
		t.Fatal(err)
	}
	return b
}

func stagingProfile() config.Environment {
	e, _ := (&config.Config{}).Profile("staging")
	return e
}

// devShaped is what today's dev static-site plan contains (one NAT, 1 task, open HTTP ALB).
func devShaped(t *testing.T) []byte {
	return planOf(t,
		rc("module.network.aws_subnet.public[0]", "module.network", "aws_subnet", map[string]any{"tags": map[string]any{"Tier": "public"}}),
		rc("module.network.aws_subnet.public[1]", "module.network", "aws_subnet", map[string]any{"tags": map[string]any{"Tier": "public"}}),
		rc("module.network.aws_nat_gateway.this[0]", "module.network", "aws_nat_gateway", map[string]any{}),
		rc("module.alb.aws_lb.this", "module.alb", "aws_lb", map[string]any{"internal": false, "enable_deletion_protection": false}),
		rc(`module.alb.aws_vpc_security_group_ingress_rule.listener["0.0.0.0/0"]`, "module.alb", "aws_vpc_security_group_ingress_rule", map[string]any{"cidr_ipv4": "0.0.0.0/0"}),
		rc("module.web.aws_ecs_service.this", "module.web", "aws_ecs_service", map[string]any{"name": "web", "desired_count": 1}),
		rc("module.web.aws_ecs_task_definition.this", "module.web", "aws_ecs_task_definition", map[string]any{"family": "static-site-web", "cpu": "256", "memory": "512"}),
		rc("module.redis.aws_ecs_service.this", "module.redis", "aws_ecs_service", map[string]any{"name": "redis", "desired_count": 1}),
		rc("module.db.aws_db_instance.this", "module.db", "aws_db_instance", map[string]any{"multi_az": false, "deletion_protection": false, "backup_retention_period": 1}),
		rc("module.web.aws_cloudwatch_log_group.this", "module.web", "aws_cloudwatch_log_group", map[string]any{"retention_in_days": 30}),
	)
}

func TestEnvironmentGateBlocksDevShapedPlanInStaging(t *testing.T) {
	fs, err := CheckEnvironment(devShaped(t), stagingProfile(), "staging", true, []string{"redis"})
	if err != nil {
		t.Fatal(err)
	}
	ids := map[string]int{}
	for _, f := range fs {
		ids[f.ID]++
		if !f.Blocking || f.Tool != "environment" {
			t.Errorf("environment findings block: %+v", f)
		}
		if strings.Contains(f.Resource, "redis") {
			t.Errorf("container datastores stay single-task: %+v", f)
		}
	}
	for _, id := range []string{"ENV-001", "ENV-002", "ENV-003", "ENV-004", "ENV-005", "ENV-006", "ENV-007", "ENV-008", "ENV-009", "ENV-010"} {
		if ids[id] == 0 {
			t.Errorf("missing %s in %+v", id, fs)
		}
	}
}

func TestEnvironmentGatePassesDevAndCompliantStaging(t *testing.T) {
	dev, _ := (&config.Config{}).Profile("dev")
	if fs, _ := CheckEnvironment(devShaped(t), dev, "dev", true, nil); len(fs) != 0 {
		t.Errorf("dev profile has no requirements: %+v", fs)
	}
	ok := planOf(t,
		rc("module.network.aws_subnet.public[0]", "module.network", "aws_subnet", map[string]any{"tags": map[string]any{"Tier": "public"}}),
		rc("module.network.aws_subnet.public[1]", "module.network", "aws_subnet", map[string]any{"tags": map[string]any{"Tier": "public"}}),
		rc("module.network.aws_nat_gateway.this[0]", "module.network", "aws_nat_gateway", map[string]any{}),
		rc("module.network.aws_nat_gateway.this[1]", "module.network", "aws_nat_gateway", map[string]any{}),
		rc("module.alb.aws_lb.this", "module.alb", "aws_lb", map[string]any{"internal": false, "enable_deletion_protection": true}),
		rc("module.alb.aws_vpc_security_group_ingress_rule.cloudfront[0]", "module.alb", "aws_vpc_security_group_ingress_rule", map[string]any{"prefix_list_id": "pl-1"}),
		rc("module.web_cdn.aws_cloudfront_distribution.this", "module.web_cdn", "aws_cloudfront_distribution", map[string]any{}),
		rc("module.web.aws_ecs_service.this", "module.web", "aws_ecs_service", map[string]any{"name": "web", "desired_count": 2}),
		rc("module.web.aws_ecs_task_definition.this", "module.web", "aws_ecs_task_definition", map[string]any{"family": "x-web", "cpu": "512", "memory": "1024"}),
		rc("module.web.aws_appautoscaling_target.this[0]", "module.web", "aws_appautoscaling_target", map[string]any{"service_namespace": "ecs", "min_capacity": 2, "max_capacity": 4}),
		rc(`module.web.aws_appautoscaling_policy.this["cpu"]`, "module.web", "aws_appautoscaling_policy", map[string]any{"service_namespace": "ecs"}),
		rc("module.db.aws_db_instance.this", "module.db", "aws_db_instance", map[string]any{"multi_az": true, "deletion_protection": true, "backup_retention_period": 7, "allocated_storage": 20, "max_allocated_storage": 100}),
		rc("module.web.aws_cloudwatch_log_group.this", "module.web", "aws_cloudwatch_log_group", map[string]any{"retention_in_days": 365}),
	)
	if fs, _ := CheckEnvironment(ok, stagingProfile(), "staging", true, nil); len(fs) != 0 {
		t.Errorf("compliant staging plan blocked: %+v", fs)
	}
}

func TestEnvironmentFindingsAreNeverAccepted(t *testing.T) {
	c := &config.Config{AcceptedRisks: []config.AcceptedRisk{{IDs: []string{"ENV-001"}, Environments: []string{"staging"}, Reason: "no"}}}
	rep := &Report{Environment: "staging", Findings: []Finding{{Tool: "environment", ID: "ENV-001", Blocking: true}}}
	finalise(rep, c)
	if !rep.Blocked || rep.Findings[0].Accepted != "" {
		t.Fatal("an environment requirement cannot be accepted away by the risk register")
	}
}

// scaledPlan is a staging plan with one application service, one container datastore and a database.
func scaledPlan(t *testing.T, target map[string]any, policies int, db map[string]any) []byte {
	rcs := []map[string]any{
		rc("module.web.aws_ecs_service.this", "module.web", "aws_ecs_service", map[string]any{"name": "web", "desired_count": 2}),
		rc("module.redis.aws_ecs_service.this", "module.redis", "aws_ecs_service", map[string]any{"name": "redis", "desired_count": 1}),
		rc("module.db.aws_db_instance.this", "module.db", "aws_db_instance", db),
	}
	if target != nil {
		rcs = append(rcs, rc("module.web.aws_appautoscaling_target.this[0]", "module.web", "aws_appautoscaling_target", target))
	}
	for i := 0; i < policies; i++ {
		rcs = append(rcs, rc(fmt.Sprintf("module.web.aws_appautoscaling_policy.this[%d]", i), "module.web", "aws_appautoscaling_policy", map[string]any{"service_namespace": "ecs"}))
	}
	return planOf(t, rcs...)
}

func scalingOnly() config.Environment {
	return config.Environment{AutoscalingMin: 2, AutoscalingMax: 4, DBStorageAutoscaling: true}
}

func TestEnvironmentGateAutoscaling(t *testing.T) {
	db := map[string]any{"allocated_storage": 20, "max_allocated_storage": 100}
	good := map[string]any{"service_namespace": "ecs", "min_capacity": 2, "max_capacity": 6}
	cases := []struct {
		name     string
		target   map[string]any
		policies int
		realAWS  bool
		want     int
	}{
		{"compliant", good, 1, true, 0},
		{"no autoscaling", nil, 0, true, 1},
		{"max too low", map[string]any{"service_namespace": "ecs", "min_capacity": 2, "max_capacity": 3}, 1, true, 1},
		{"min too low", map[string]any{"service_namespace": "ecs", "min_capacity": 1, "max_capacity": 4}, 1, true, 1},
		{"no policy", good, 0, true, 1},
		{"emulator is exempt", nil, 0, false, 0},
	}
	for _, c := range cases {
		fs, err := CheckEnvironment(scaledPlan(t, c.target, c.policies, db), scalingOnly(), "staging", c.realAWS, []string{"redis"})
		if err != nil {
			t.Fatal(err)
		}
		n := 0
		for _, f := range fs {
			if f.ID == "ENV-009" {
				n++
				if strings.Contains(f.Resource, "redis") {
					t.Errorf("%s: container datastores do not autoscale: %+v", c.name, f)
				}
			}
		}
		if n != c.want {
			t.Errorf("%s: %d ENV-009 findings, want %d: %+v", c.name, n, c.want, fs)
		}
	}
}

func TestEnvironmentGateStorageAutoscaling(t *testing.T) {
	good := map[string]any{"service_namespace": "ecs", "min_capacity": 2, "max_capacity": 4}
	for _, c := range []struct {
		db   map[string]any
		want bool
	}{
		{map[string]any{"allocated_storage": 20, "max_allocated_storage": 100}, false},
		{map[string]any{"allocated_storage": 20}, true},
		{map[string]any{"allocated_storage": 20, "max_allocated_storage": 20}, true},
		{map[string]any{"allocated_storage": 20, "max_allocated_storage": 0}, true},
		{map[string]any{"max_allocated_storage": 100}, false}, // read replica: allocated_storage unknown
	} {
		fs, _ := CheckEnvironment(scaledPlan(t, good, 1, c.db), scalingOnly(), "staging", false, []string{"redis"})
		got := false
		for _, f := range fs {
			got = got || f.ID == "ENV-010"
		}
		if got != c.want {
			t.Errorf("db %v: ENV-010 = %v, want %v (%+v)", c.db, got, c.want, fs)
		}
	}
	dev, _ := (&config.Config{}).Profile("dev")
	if fs, _ := CheckEnvironment(scaledPlan(t, nil, 0, map[string]any{"allocated_storage": 20}), dev, "dev", true, nil); len(fs) != 0 {
		t.Errorf("dev has no scaling requirement: %+v", fs)
	}
}
