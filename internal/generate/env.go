package generate

import (
	"fmt"
	"math/big"
	"path"
	"sort"
	"strings"

	"github.com/hashicorp/hcl/v2"
	"github.com/hashicorp/hcl/v2/hclsyntax"
	"github.com/zclconf/go-cty/cty"

	"infra-pilot/internal/config"
	"infra-pilot/internal/spec"
)

// Environment profiles (config.Environment) shape a deployment for its environment. They are
// applied in three places so that none depends on the AI following a prompt:
//   - ApplyProfile raises the reviewed spec deterministically (replicas, sizing floor, CDN front door);
//   - EnvironmentTask passes the exact values to the AI in the generation task;
//   - GuardEnvironment rejects generated main.tf that does not meet them (the AI repairs it), and
//     the "environment" gate re-checks the plan JSON before approval (gates/env.go).

// ApplyProfile raises the spec to the environment's floor and returns notes describing each change.
// realAWS is true for a real AWS account (the CDN front door is only added there: the emulator has
// no internet-facing load balancer).
func ApplyProfile(s *spec.Spec, e config.Environment, realAWS bool) []string {
	var notes []string
	for i := range s.Services {
		sv := &s.Services[i]
		rt := s.EffectiveRuntime(*sv)
		if rt == "function" {
			continue
		}
		if e.MinReplicas > 1 && sv.Replicas < e.MinReplicas {
			notes = append(notes, fmt.Sprintf("%s profile: %s replicas %d -> %d", s.Environment, sv.Name, sv.Replicas, e.MinReplicas))
			sv.Replicas = e.MinReplicas
		}
		if (e.MinCPU > 0 || e.MinMemory > 0) && rt == "serverless-container" && s.Target.Cloud == "aws" {
			c, m := spec.FargateFloor(sv.CPU, sv.Memory, e.MinCPU, e.MinMemory)
			if c != sv.CPU || m != sv.Memory {
				notes = append(notes, fmt.Sprintf("%s profile: %s size cpu %d/memory %d -> cpu %d/memory %d", s.Environment, sv.Name, sv.CPU, sv.Memory, c, m))
				sv.CPU, sv.Memory = c, m
			}
		} else if e.MinCPU > 0 || e.MinMemory > 0 {
			if sv.CPU < e.MinCPU {
				sv.CPU = e.MinCPU
			}
			if sv.Memory < e.MinMemory {
				sv.Memory = e.MinMemory
			}
		}
	}
	if e.HTTPSViaCDN && realAWS && s.Target.Cloud == "aws" {
		fronted := map[string]bool{}
		for _, r := range s.Resources {
			if svc, ok := strings.CutPrefix(r.Origin, "service:"); ok && r.Kind == "cdn" {
				fronted[svc] = true
			}
		}
		for _, sv := range s.Services {
			rt := s.EffectiveRuntime(sv)
			if !sv.Public || fronted[sv.Name] || (rt != "serverless-container" && rt != "vm") {
				continue
			}
			name := cdnName(sv.Name)
			s.Resources = append(s.Resources, spec.Resource{Name: name, Kind: "cdn", Origin: "service:" + sv.Name})
			notes = append(notes, fmt.Sprintf("%s profile: public service %s is served over HTTPS through CloudFront (resource %s, default *.cloudfront.net certificate); its load balancer accepts only CloudFront", s.Environment, sv.Name, name))
		}
	}
	return notes
}

func cdnName(svc string) string {
	n := svc + "-cdn"
	if len(n) > 40 {
		n = strings.TrimRight(n[:36], "-") + "-cdn"
	}
	return n
}

// EnvironmentTask is the environment section of the generation task ("" when the profile asks for
// nothing beyond the module defaults, as for dev).
func EnvironmentTask(env string, e config.Environment, realAWS bool) string {
	req := e.Requirements()
	if len(req) == 0 {
		return ""
	}
	var b strings.Builder
	fmt.Fprintf(&b, "\n## Environment profile: %s\n", env)
	if e.Description != "" {
		b.WriteString(e.Description + "\n")
	}
	b.WriteString("These values are enforced by infra-pilot's guard and plan gate; main.tf that misses one is rejected. Set each value literally (no variables or conditionals).\n")
	for _, r := range req {
		if !realAWS && (strings.Contains(r, "cloudfront") || strings.HasPrefix(r, config.AutoscalingTaskNote)) {
			continue
		}
		b.WriteString("- " + r + "\n")
	}
	return b.String()
}

// GuardEnvironment checks the generated main.tf against the environment profile. It returns one
// problem per unmet requirement (empty for dev). Only literal values count: a requirement that is
// hidden behind an expression cannot be verified before the plan and is rejected.
func GuardEnvironment(src []byte, e config.Environment, s *spec.Spec, realAWS bool) []string {
	if len(e.Requirements()) == 0 {
		return nil
	}
	body, _ := parse(src, "main.tf")
	if body == nil {
		return nil // GuardMain reports the parse error
	}
	env := s.Environment
	datastores := map[string]bool{}
	for _, d := range s.Datastores {
		datastores[strings.ToLower(d.Name)] = true
	}
	var errs []string
	fail := func(b *hclsyntax.Block, f string, a ...any) {
		errs = append(errs, fmt.Sprintf("main.tf line %d: module %q (%s environment): %s", b.DefRange().Start.Line, strings.Join(b.Labels, ""), env, fmt.Sprintf(f, a...)))
	}
	var albs []*hclsyntax.Block
	cdnOrigins := map[string]bool{} // alb module labels referenced by a cloudfront-distribution
	for _, b := range body.Blocks {
		if b.Type != "module" {
			continue
		}
		src, ok := literal(b, "source")
		if !ok {
			continue
		}
		switch path.Base(src) {
		case "vpc-network":
			if e.NATGatewayPerAZ && boolAttr(b, "public_subnets", false) == "true" && boolAttr(b, "nat_gateway_per_az", false) != "true" {
				fail(b, "set nat_gateway_per_az = true (one NAT gateway per availability zone)")
			}
		case "rds-database":
			if e.DBMultiAZ && boolAttr(b, "multi_az", false) != "true" {
				fail(b, "set multi_az = true")
			}
			if e.DeletionProtection && boolAttr(b, "deletion_protection", false) != "true" {
				fail(b, "set deletion_protection = true (infra-pilot turns it off itself when a destroy is approved)")
			}
			if e.BackupRetentionDays > 0 {
				if n, lit := numAttr(b, "backup_retention_days", 7); !lit || n < e.BackupRetentionDays {
					fail(b, "set backup_retention_days to at least %d", e.BackupRetentionDays)
				}
			}
			if e.DBStorageAutoscaling {
				alloc, _ := numAttr(b, "allocated_storage", 20)
				if n, lit := numAttr(b, "max_allocated_storage", 0); !lit || n <= alloc {
					fail(b, "set max_allocated_storage greater than allocated_storage (%d), for example %d (storage autoscaling)", alloc, max(alloc*5, 100))
				}
			}
		case "alb-load-balancer":
			if e.DeletionProtection && boolAttr(b, "deletion_protection", true) != "true" {
				fail(b, "keep deletion_protection = true")
			}
			albs = append(albs, b)
		case "ecs-service":
			if isDatastoreModule(b, src, datastores) {
				break
			}
			if e.MinReplicas > 1 {
				if n, lit := numAttr(b, "desired_count", 1); !lit || n < e.MinReplicas {
					fail(b, "set desired_count to at least %d (literal number)", e.MinReplicas)
				}
			}
			if e.MinCPU > 0 {
				if n, lit := numAttr(b, "cpu", 256); !lit || n < e.MinCPU {
					fail(b, "set cpu to at least %d", e.MinCPU)
				}
			}
			if e.MinMemory > 0 {
				if n, lit := numAttr(b, "memory", 512); !lit || n < e.MinMemory {
					fail(b, "set memory to at least %d", e.MinMemory)
				}
			}
			if e.AutoscalingMax > 0 && realAWS {
				if n, lit := numAttr(b, "autoscaling_max_count", 0); !lit || n < e.AutoscalingMax {
					fail(b, "set autoscaling_max_count to at least %d (literal number; turns on autoscaling)", e.AutoscalingMax)
				}
				desired, _ := numAttr(b, "desired_count", 1)
				if n, lit := numAttr(b, "autoscaling_min_count", desired); !lit || n < max(e.AutoscalingMin, 1) {
					fail(b, "set autoscaling_min_count (or desired_count) to at least %d", max(e.AutoscalingMin, 1))
				}
			}
		case "cloudfront-distribution":
			if a, ok := b.Body.Attributes["custom_origin_domain_name"]; ok {
				for _, t := range a.Expr.Variables() {
					if t.RootName() == "module" && len(t) > 1 {
						if ta, ok := t[1].(hcl.TraverseAttr); ok {
							cdnOrigins[ta.Name] = true
						}
					}
				}
			}
		}
		if e.LogRetentionDays > 0 {
			if _, has := b.Body.Attributes["log_retention_days"]; has {
				if n, lit := numAttr(b, "log_retention_days", 0); !lit || n < e.LogRetentionDays {
					fail(b, "set log_retention_days to at least %d (or leave the module default)", e.LogRetentionDays)
				}
			}
		}
	}
	if e.HTTPSViaCDN && realAWS {
		for _, b := range albs {
			if boolAttr(b, "internet_facing", false) != "true" {
				continue
			}
			label := strings.Join(b.Labels, "")
			if boolAttr(b, "cloudfront_only", false) != "true" {
				fail(b, "set cloudfront_only = true: viewers reach the service through CloudFront over HTTPS only")
			}
			if !cdnOrigins[label] {
				fail(b, "add a cloudfront-distribution (origin_type = \"custom\", custom_origin_domain_name = module.%s.dns_name, custom_origin_protocol_policy = \"http-only\") and use https://${module.<cdn>.domain_name} as the public endpoint", label)
			}
		}
	}
	sort.Strings(errs)
	return errs
}

// boolAttr returns "true"/"false" for a literal bool attribute, def when absent, "" when not literal.
func boolAttr(b *hclsyntax.Block, name string, def bool) string {
	a, ok := b.Body.Attributes[name]
	if !ok {
		return fmt.Sprint(def)
	}
	v, diags := a.Expr.Value(nil)
	if diags.HasErrors() || v.IsNull() || !v.IsKnown() || !v.Type().Equals(cty.Bool) {
		return ""
	}
	return fmt.Sprint(v.True())
}

// numAttr returns a literal number attribute (def when absent); lit is false when it is not literal.
func numAttr(b *hclsyntax.Block, name string, def int) (int, bool) {
	a, ok := b.Body.Attributes[name]
	if !ok {
		return def, true
	}
	v, diags := a.Expr.Value(nil)
	if diags.HasErrors() || v.IsNull() || !v.IsKnown() || !v.Type().Equals(cty.Number) {
		return 0, false
	}
	f := v.AsBigFloat()
	n, _ := f.Int(new(big.Int))
	return int(n.Int64()), true
}

// isDatastoreModule reports whether an ecs-service module runs a container datastore of the spec
// (those stay single-replica: a second postgres or redis task would be a separate, empty store).
func isDatastoreModule(b *hclsyntax.Block, _ string, datastores map[string]bool) bool {
	label := strings.ToLower(strings.Join(b.Labels, ""))
	name, _ := literal(b, "name")
	name = strings.ToLower(name)
	for d := range datastores {
		if label == strings.ReplaceAll(d, "-", "_") || name == d {
			return true
		}
	}
	return false
}
