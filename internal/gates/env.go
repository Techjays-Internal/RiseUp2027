package gates

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"strconv"
	"strings"

	"infra-pilot/internal/config"
)

// EnvPrefix marks findings of the environment gate. They are never accepted by the risk register:
// an environment profile is a requirement, not a risk to accept.
const EnvPrefix = "ENV-"

// environment checks the plan against the environment profile (in.Profile): the deterministic
// backstop behind the prompt and the main.tf guard. It reads resolved values from the plan JSON,
// so module defaults and expressions are covered too.
func environment(_ context.Context, in Inputs) ([]Finding, string, error) {
	if in.Profile == nil || len(in.Profile.Requirements()) == 0 {
		return nil, "", errSkipped
	}
	b, err := os.ReadFile(in.PlanJSON)
	if err != nil {
		return nil, "", err
	}
	fs, err := CheckEnvironment(b, *in.Profile, in.Env, in.RealAWS, in.Datastores)
	return fs, in.Env + " profile", err
}

type planChange struct {
	Address    string `json:"address"`
	ModuleAddr string `json:"module_address"`
	Type       string `json:"type"`
	Change     struct {
		Actions []string       `json:"actions"`
		After   map[string]any `json:"after"`
	} `json:"change"`
}

// CheckEnvironment returns a blocking finding for every resource in the plan that does not meet
// the profile. datastores are the spec's datastore names (their container services stay at 1 task).
func CheckEnvironment(planJSON []byte, e config.Environment, env string, realAWS bool, datastores []string) ([]Finding, error) {
	var plan struct {
		ResourceChanges []planChange `json:"resource_changes"`
	}
	if err := json.Unmarshal(planJSON, &plan); err != nil {
		return nil, err
	}
	var fs []Finding
	add := func(id string, c planChange, f string, a ...any) {
		fs = append(fs, Finding{Tool: "environment", ID: id, Resource: c.Address, Severity: "HIGH", Blocking: true,
			Title: fmt.Sprintf("%s environment: %s", env, fmt.Sprintf(f, a...))})
	}
	isStore := func(c planChange) bool {
		mod := strings.TrimPrefix(c.ModuleAddr, "module.")
		name, _ := c.Change.After["name"].(string)
		family, _ := c.Change.After["family"].(string)
		for _, d := range datastores {
			if mod == strings.ReplaceAll(d, "-", "_") || mod == d || name == d || strings.HasSuffix(family, "-"+d) || family == d {
				return true
			}
		}
		return false
	}
	publicSubnets, nats, cdns := 0, 0, 0
	var services []planChange              // application ECS services (not container datastores)
	scaling := map[string]map[string]any{} // module address -> aws_appautoscaling_target values
	scalingPolicies := map[string]int{}    // module address -> target-tracking policies
	var publicLBs []planChange
	openIngress := map[string]planChange{} // module address -> 0.0.0.0/0 ingress rule
	for _, c := range plan.ResourceChanges {
		if len(c.Change.Actions) == 1 && c.Change.Actions[0] == "delete" || c.Change.After == nil {
			continue
		}
		a := c.Change.After
		switch c.Type {
		case "aws_db_instance":
			if e.DBMultiAZ && !isTrue(a["multi_az"]) {
				add("ENV-001", c, "the database must be Multi-AZ (rds-database multi_az = true)")
			}
			if e.DeletionProtection && !isTrue(a["deletion_protection"]) {
				add("ENV-002", c, "the database must have deletion protection (rds-database deletion_protection = true)")
			}
			if n, ok := num(a["backup_retention_period"]); e.BackupRetentionDays > 0 && (!ok || n < e.BackupRetentionDays) {
				add("ENV-003", c, "backups must be kept at least %d days", e.BackupRetentionDays)
			}
			if e.DBStorageAutoscaling {
				mx, ok := num(a["max_allocated_storage"])
				alloc, known := num(a["allocated_storage"]) // unknown for read replicas
				if !ok || mx <= 0 || (known && mx <= alloc) {
					add("ENV-010", c, "storage autoscaling must be on (rds-database max_allocated_storage greater than allocated_storage)")
				}
			}
		case "aws_lb":
			if e.DeletionProtection && !isTrue(a["enable_deletion_protection"]) {
				add("ENV-002", c, "the load balancer must have deletion protection (alb-load-balancer deletion_protection = true)")
			}
			if internal, ok := a["internal"].(bool); ok && !internal {
				publicLBs = append(publicLBs, c)
			}
		case "aws_ecs_service":
			if n, ok := num(a["desired_count"]); e.MinReplicas > 1 && !isStore(c) && (!ok || n < e.MinReplicas) {
				add("ENV-004", c, "the service must run at least %d tasks (ecs-service desired_count)", e.MinReplicas)
			}
			if !isStore(c) {
				services = append(services, c)
			}
		case "aws_appautoscaling_target":
			if a["service_namespace"] == "ecs" {
				scaling[c.ModuleAddr] = a
			}
		case "aws_appautoscaling_policy":
			if a["service_namespace"] == "ecs" || a["service_namespace"] == nil {
				scalingPolicies[c.ModuleAddr]++
			}
		case "aws_ecs_task_definition":
			if n, ok := num(a["cpu"]); e.MinCPU > 0 && !isStore(c) && ok && n < e.MinCPU {
				add("ENV-008", c, "tasks must have at least cpu %d", e.MinCPU)
			}
			if n, ok := num(a["memory"]); e.MinMemory > 0 && !isStore(c) && ok && n < e.MinMemory {
				add("ENV-008", c, "tasks must have at least memory %d MiB", e.MinMemory)
			}
		case "aws_subnet":
			if tags, ok := a["tags"].(map[string]any); ok && tags["Tier"] == "public" {
				publicSubnets++
			}
		case "aws_nat_gateway":
			nats++
		case "aws_cloudwatch_log_group":
			// 0 means "never expire", which meets any minimum.
			if n, ok := num(a["retention_in_days"]); e.LogRetentionDays > 0 && ok && n != 0 && n < e.LogRetentionDays {
				add("ENV-006", c, "logs must be kept at least %d days", e.LogRetentionDays)
			}
		case "aws_cloudfront_distribution":
			cdns++
		case "aws_vpc_security_group_ingress_rule":
			if a["cidr_ipv4"] == "0.0.0.0/0" {
				openIngress[c.ModuleAddr] = c
			}
		}
	}
	if e.NATGatewayPerAZ && publicSubnets > 0 && nats < publicSubnets {
		add("ENV-005", planChange{Address: "aws_nat_gateway"}, "one NAT gateway per availability zone is required (%d public subnets, %d NAT gateways; vpc-network nat_gateway_per_az = true)", publicSubnets, nats)
	}
	if e.AutoscalingMax > 0 && realAWS {
		min := max(e.AutoscalingMin, 1)
		for _, sv := range services {
			t, ok := scaling[sv.ModuleAddr]
			if !ok {
				add("ENV-009", sv, "the service must autoscale (ecs-service autoscaling_max_count >= %d, autoscaling_min_count >= %d)", e.AutoscalingMax, min)
				continue
			}
			lo, okLo := num(t["min_capacity"])
			hi, okHi := num(t["max_capacity"])
			if !okLo || lo < min || !okHi || hi < e.AutoscalingMax {
				add("ENV-009", sv, "autoscaling must run between at least %d and at least %d tasks (got min %v, max %v)", min, e.AutoscalingMax, t["min_capacity"], t["max_capacity"])
			}
			if scalingPolicies[sv.ModuleAddr] == 0 {
				add("ENV-009", sv, "autoscaling needs at least one target-tracking policy (ecs-service autoscaling_cpu_target)")
			}
		}
	}
	if e.HTTPSViaCDN && realAWS {
		for _, lb := range publicLBs {
			if cdns == 0 {
				add("ENV-007", lb, "the internet-facing load balancer must be served over HTTPS through a cloudfront-distribution")
			}
			if r, open := openIngress[lb.ModuleAddr]; open {
				add("ENV-007", r, "the internet-facing load balancer must accept only CloudFront (alb-load-balancer cloudfront_only = true), not 0.0.0.0/0")
			}
		}
	}
	return fs, nil
}

func isTrue(v any) bool { b, ok := v.(bool); return ok && b }

// num reads a plan number (JSON number or numeric string, e.g. task cpu "512").
func num(v any) (int, bool) {
	switch x := v.(type) {
	case float64:
		return int(x), true
	case string:
		n, err := strconv.Atoi(x)
		return n, err == nil
	}
	return 0, false
}
