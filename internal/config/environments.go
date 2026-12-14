package config

import (
	"fmt"
	"os"
	"regexp"
	"slices"
	"sort"
	"strings"
)

// DefaultEnvironment is the environment used when none is given (today's behaviour).
const DefaultEnvironment = "dev"

// Environment is an environment profile: the production-shaping requirements a deployment in
// that environment must meet. The same module library and the same `infra-pilot deploy` command
// serve every environment; only these values differ. A zero value means "no requirement beyond
// the module defaults", which is exactly what dev deployments did before profiles existed.
//
// The values are given to the AI in the generation task AND enforced deterministically: by the
// Terraform guard on the generated main.tf (with AI repair) and by the "environment" gate on the
// plan JSON (blocking, never accepted by the risk register). Prompts are not guards.
type Environment struct {
	// Description is shown in docs and in the generation task.
	Description string `yaml:"description"`
	// NATGatewayPerAZ requires one NAT gateway per availability zone (vpc-network
	// nat_gateway_per_az = true) when the network has public subnets. false = one shared NAT.
	NATGatewayPerAZ bool `yaml:"nat_gateway_per_az"`
	// MinReplicas is the minimum task/replica count of every application service (0 or 1 = any).
	MinReplicas int `yaml:"min_replicas"`
	// DBMultiAZ requires a Multi-AZ standby on every managed relational database.
	DBMultiAZ bool `yaml:"db_multi_az"`
	// DeletionProtection requires deletion protection on databases and load balancers.
	DeletionProtection bool `yaml:"deletion_protection"`
	// BackupRetentionDays is the minimum automated backup retention of managed databases (0 = module default).
	BackupRetentionDays int `yaml:"backup_retention_days"`
	// LogRetentionDays is the minimum CloudWatch log retention (0 = module default).
	LogRetentionDays int `yaml:"log_retention_days"`
	// MinCPU and MinMemory are the sizing floor of every container service (Fargate units / MiB; 0 = none).
	MinCPU    int `yaml:"min_cpu"`
	MinMemory int `yaml:"min_memory"`
	// HTTPSViaCDN fronts every public load-balanced service with a CloudFront distribution on a real
	// AWS account, so viewers get HTTPS from the default *.cloudfront.net certificate even without a
	// domain, and the load balancer accepts traffic only from CloudFront (alb cloudfront_only = true).
	HTTPSViaCDN bool `yaml:"https_via_cdn"`
	// AutoscalingMin and AutoscalingMax require Application Auto Scaling on every application ECS
	// service on a real AWS account: ecs-service autoscaling_max_count >= AutoscalingMax and
	// autoscaling_min_count (default desired_count) >= AutoscalingMin. 0 = no requirement. The
	// emulator is exempt (as for the CDN front door): it is not assumed to run Application Auto Scaling.
	AutoscalingMin int `yaml:"autoscaling_min"`
	AutoscalingMax int `yaml:"autoscaling_max"`
	// DBStorageAutoscaling requires RDS storage autoscaling on every managed relational database
	// (rds-database max_allocated_storage greater than allocated_storage).
	DBStorageAutoscaling bool `yaml:"db_storage_autoscaling"`
}

// AutoscalingTaskNote marks the requirement line that applies on a real AWS account only.
const AutoscalingTaskNote = "on a real AWS account, every application ecs-service autoscales"

// BuiltinEnvironments are used when infra-pilot.yaml does not define an environment of that name.
// An entry in `environments:` replaces the built-in entry of the same name entirely.
var BuiltinEnvironments = map[string]Environment{
	"dev": {Description: "Short-lived development environment: smallest sizes, one NAT gateway, disposable data (module defaults)."},
	"staging": {
		Description:          "Production-shaped pre-production environment built from the same modules: zone-redundant network and services, protected and backed-up data, HTTPS for viewers.",
		NATGatewayPerAZ:      true,
		MinReplicas:          2,
		DBMultiAZ:            true,
		DeletionProtection:   true,
		BackupRetentionDays:  7,
		LogRetentionDays:     365,
		MinCPU:               512,
		MinMemory:            1024,
		HTTPSViaCDN:          true,
		AutoscalingMin:       2,
		AutoscalingMax:       4,
		DBStorageAutoscaling: true,
	},
}

// KnownRiskEnvironments may appear in accepted_risks even without a profile (names used by the
// risk register before environment profiles existed).
var KnownRiskEnvironments = []string{"dev", "test", "staging", "prod"}

var envNameRx = regexp.MustCompile(`^[a-z][a-z0-9-]{0,19}$`)

// Profile returns the profile of an environment ("" = dev). ok is false for unknown environments,
// whose profile is the zero value (no extra requirements).
func (c *Config) Profile(env string) (Environment, bool) {
	if env == "" {
		env = DefaultEnvironment
	}
	if e, ok := c.Environments[env]; ok {
		return e, true
	}
	e, ok := BuiltinEnvironments[env]
	return e, ok
}

// EnvironmentNames lists every environment with a profile, sorted.
func (c *Config) EnvironmentNames() []string {
	set := map[string]bool{}
	for n := range BuiltinEnvironments {
		set[n] = true
	}
	for n := range c.Environments {
		set[n] = true
	}
	var out []string
	for n := range set {
		out = append(out, n)
	}
	sort.Strings(out)
	return out
}

// CheckEnvironment returns an error when env has no profile (a deployment must not silently get
// dev-shaped infrastructure under another environment's name).
func (c *Config) CheckEnvironment(env string) error {
	if _, ok := c.Profile(env); !ok {
		return fmt.Errorf("environment %q has no profile: use one of %s, or define it under environments: in %s",
			env, strings.Join(c.EnvironmentNames(), ", "), FileName)
	}
	return nil
}

// Requirements lists the profile's requirements as short sentences (empty for dev). They are
// passed to the AI verbatim and shown in docs.
func (e Environment) Requirements() []string {
	var r []string
	if e.NATGatewayPerAZ {
		r = append(r, "vpc-network with public_subnets = true must set nat_gateway_per_az = true (one NAT gateway per availability zone)")
	}
	if e.MinReplicas > 1 {
		r = append(r, fmt.Sprintf("every application service runs at least %d replicas (ecs-service desired_count >= %d, set literally); container datastores stay at 1", e.MinReplicas, e.MinReplicas))
	}
	if e.MinCPU > 0 || e.MinMemory > 0 {
		r = append(r, fmt.Sprintf("container services use at least cpu %d and memory %d (valid Fargate pairs)", e.MinCPU, e.MinMemory))
	}
	if e.DBMultiAZ {
		r = append(r, "every rds-database sets multi_az = true")
	}
	if e.DeletionProtection {
		r = append(r, "every rds-database sets deletion_protection = true; every alb-load-balancer keeps deletion_protection = true")
	}
	if e.BackupRetentionDays > 0 {
		r = append(r, fmt.Sprintf("every rds-database keeps backups for at least %d days (backup_retention_days >= %d)", e.BackupRetentionDays, e.BackupRetentionDays))
	}
	if e.LogRetentionDays > 0 {
		r = append(r, fmt.Sprintf("log_retention_days, where a module accepts it, is at least %d (or left at the module default)", e.LogRetentionDays))
	}
	if e.AutoscalingMax > 0 {
		min := max(e.AutoscalingMin, 1)
		r = append(r, fmt.Sprintf("%s with Application Auto Scaling: ecs-service autoscaling_max_count >= %d and autoscaling_min_count >= %d (leave it unset to use desired_count), set literally; container datastores do not autoscale", AutoscalingTaskNote, e.AutoscalingMax, min))
	}
	if e.DBStorageAutoscaling {
		r = append(r, "every rds-database turns on storage autoscaling: max_allocated_storage greater than allocated_storage (for example allocated_storage 20, max_allocated_storage 100), set literally")
	}
	if e.HTTPSViaCDN {
		r = append(r, "on a real AWS account, every internet-facing alb-load-balancer sets cloudfront_only = true and is the custom origin of a cloudfront-distribution; the public endpoint is https://<distribution domain_name>")
	}
	return r
}

// DeploymentName is the deployment (and resource name prefix) of an app in an environment. dev
// keeps the bare app name, so existing deployments, state keys and resources are unchanged;
// every other environment gets its own deployments/<app>-<env>/ folder, state key and resource
// names, so it can live in the same account next to dev without collisions.
func DeploymentName(app, env string) string {
	if env == "" || env == DefaultEnvironment || strings.HasSuffix(app, "-"+env) {
		return app
	}
	return app + "-" + env
}

// BaseApp returns the app name a deployment was derived from ("shop-staging", "staging" -> "shop").
func BaseApp(deployment, env string) string {
	if env == "" || env == DefaultEnvironment {
		return deployment
	}
	return strings.TrimSuffix(deployment, "-"+env)
}

func (c *Config) validateEnvironments() error {
	for n, e := range c.Environments {
		if !envNameRx.MatchString(n) {
			return fmt.Errorf("environments.%s: names are lowercase letters, digits and hyphens (max 20)", n)
		}
		if e.MinReplicas < 0 || e.MinCPU < 0 || e.MinMemory < 0 || e.BackupRetentionDays < 0 || e.LogRetentionDays < 0 || e.AutoscalingMin < 0 || e.AutoscalingMax < 0 {
			return fmt.Errorf("environments.%s: values must not be negative", n)
		}
		if e.AutoscalingMin > 0 && e.AutoscalingMax == 0 {
			return fmt.Errorf("environments.%s: autoscaling_min needs autoscaling_max", n)
		}
		if e.AutoscalingMax > 0 && e.AutoscalingMin > e.AutoscalingMax {
			return fmt.Errorf("environments.%s: autoscaling_min (%d) exceeds autoscaling_max (%d)", n, e.AutoscalingMin, e.AutoscalingMax)
		}
	}
	known := append(slices.Clone(KnownRiskEnvironments), c.EnvironmentNames()...)
	for i, r := range c.AcceptedRisks {
		for _, env := range r.Environments {
			if !slices.Contains(known, env) {
				return fmt.Errorf("accepted_risks[%d]: unknown environment %q (known: %s)", i, env, strings.Join(known, ", "))
			}
		}
	}
	return nil
}

// ---------------------------------------------------------------- state bucket

// StateBucketEnv overrides the AWS state bucket name (keeps account-specific names out of git).
const StateBucketEnv = "INFRA_PILOT_STATE_BUCKET"

// AWSStateBucket returns the S3 state bucket: INFRA_PILOT_STATE_BUCKET, else targets.aws.state_bucket,
// else the derived name infra-pilot-state-<account-id>-<region code> (e.g. ...-use1), which is the
// name earlier versions committed to infra-pilot.aws.yaml, so existing state is still found.
// It returns "" when no name can be derived yet (account not resolved).
func (c *Config) AWSStateBucket() string {
	if b := strings.TrimSpace(os.Getenv(StateBucketEnv)); b != "" {
		return b
	}
	a := c.Targets.AWS
	if a.StateBucket != "" {
		return a.StateBucket
	}
	if a.AccountID == "" {
		return ""
	}
	return DerivedStateBucket(a.AccountID, a.Region)
}

// DerivedStateBucket is the default bucket name for an account and region.
func DerivedStateBucket(account, region string) string {
	return "infra-pilot-state-" + account + "-" + RegionCode(region)
}

// RegionCode shortens a region name: us-east-1 -> use1, eu-west-2 -> euw2.
func RegionCode(region string) string {
	parts := strings.Split(region, "-")
	if len(parts) < 3 {
		return strings.ReplaceAll(region, "-", "")
	}
	code := parts[0]
	for _, p := range parts[1 : len(parts)-1] {
		if p != "" {
			code += p[:1]
		}
	}
	return code + parts[len(parts)-1]
}
