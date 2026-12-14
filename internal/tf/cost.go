package tf

import (
	"fmt"
	"sort"
	"strconv"
	"strings"

	tfjson "github.com/hashicorp/terraform-json"
)

// Cost estimate: a built-in, approximate monthly cost of a plan computed from `terraform show
// -json` with a small, dated price table, so every plan shows a cost even without an Infracost
// key. Resource types the table does not know are listed as "not estimated", never guessed.

// PriceDate is when the price table below was compiled.
const PriceDate = "2026-12-04"

// Hours in a month and a day (the AWS pricing convention: 730 h/month).
const (
	hoursMonth = 730.0
	hoursDay   = 24.0
)

// Price table: AWS us-east-1 on-demand list prices in USD, compiled on PriceDate from the public
// AWS pricing pages. Approximate: excludes tax, free tier, Savings Plans/Reserved pricing and
// data transfer. Hourly unless the name says otherwise.
var (
	fargateVCPUHour = map[string]float64{"X86_64": 0.04048, "ARM64": 0.03238}
	fargateGBHour   = map[string]float64{"X86_64": 0.004445, "ARM64": 0.00356}

	natGatewayHour = 0.045  // per gateway; data processing ($0.045/GB) excluded
	albHour        = 0.0225 // per ALB, plus lcuHour × 1 LCU baseline
	nlbHour        = 0.0225 // per NLB, plus nlcuHour × 1 NLCU baseline
	lcuHour        = 0.008
	nlcuHour       = 0.006
	eksControlHour = 0.10
	publicIPv4Hour = 0.005 // Elastic IP / public IPv4 address
	vpcEndpointAZ  = 0.01  // interface endpoint, per AZ (subnet); gateway endpoints are free

	gp3GBMonth        = 0.08  // EBS gp3
	gp2GBMonth        = 0.10  // EBS gp2
	rdsGBMonth        = 0.115 // RDS gp2/gp3 storage (single-AZ; ×2 for Multi-AZ)
	secretMonth       = 0.40
	kmsKeyMonth       = 1.00
	privateZoneMonth  = 0.50 // Cloud Map private DNS namespace (Route 53 hosted zone)
	defaultRDSStorage = 20.0

	// RDS (MySQL/PostgreSQL/MariaDB, single-AZ; ×2 for Multi-AZ).
	rdsHour = map[string]float64{
		"db.t4g.micro": 0.016, "db.t4g.small": 0.032, "db.t4g.medium": 0.065, "db.t4g.large": 0.129,
		"db.t3.micro": 0.017, "db.t3.small": 0.034, "db.t3.medium": 0.068, "db.t3.large": 0.136,
		"db.m7g.large": 0.168, "db.m6g.large": 0.152,
	}
	// ElastiCache (Redis OSS / Valkey priced the same here), per node.
	cacheHour = map[string]float64{
		"cache.t4g.micro": 0.016, "cache.t4g.small": 0.032, "cache.t4g.medium": 0.065,
		"cache.t3.micro": 0.017, "cache.t3.small": 0.034, "cache.t3.medium": 0.068,
	}
	// EC2 Linux, per instance (EC2 instances and EKS managed node groups).
	ec2Hour = map[string]float64{
		"t4g.micro": 0.0084, "t4g.small": 0.0168, "t4g.medium": 0.0336, "t4g.large": 0.0672,
		"t3.micro": 0.0104, "t3.small": 0.0208, "t3.medium": 0.0416, "t3.large": 0.0832,
		"m6g.large": 0.077, "m7g.large": 0.0816, "m6i.large": 0.096, "m7i.large": 0.1008,
	}
)

// regionMultiplier scales us-east-1 prices. Unknown regions use 1.0 and say so.
var regionMultiplier = map[string]float64{"us-east-1": 1.0, "us-east-2": 1.0, "us-west-2": 1.0}

// usageBased resource types have no fixed hourly charge: they cost per request, GB or message.
var usageBased = map[string]string{
	"aws_lambda_function":                 "per request and GB-second",
	"aws_apigatewayv2_api":                "per request",
	"aws_api_gateway_rest_api":            "per request",
	"aws_cloudfront_distribution":         "per GB and request",
	"aws_s3_bucket":                       "per GB stored and request",
	"aws_sqs_queue":                       "per request",
	"aws_sns_topic":                       "per publish and delivery",
	"aws_cloudwatch_log_group":            "per GB ingested and stored",
	"aws_ecr_repository":                  "per GB stored",
	"aws_elasticache_serverless_cache":    "per GB-hour and ECPU",
	"aws_flow_log":                        "per GB of logs",
	"google_cloud_run_v2_service":         "per request and vCPU/GB-second",
	"google_cloudfunctions2_function":     "per invocation and GB-second",
	"google_storage_bucket":               "per GB stored and operation",
	"google_pubsub_topic":                 "per GB of messages",
	"google_artifact_registry_repository": "per GB stored",
}

// freePrefixes are configuration resources with no charge of their own.
var freePrefixes = []string{
	"aws_iam_", "aws_security_group", "aws_vpc_security_group_", "aws_default_", "aws_subnet", "aws_route",
	"aws_internet_gateway", "aws_ecs_cluster", "aws_ecs_task_definition", "aws_lb_listener", "aws_lb_target_group",
	"aws_alb_listener", "aws_alb_target_group", "aws_s3_bucket_", "aws_s3_object", "aws_kms_alias",
	"aws_secretsmanager_secret_version", "aws_secretsmanager_secret_policy", "aws_db_subnet_group", "aws_db_parameter_group",
	"aws_elasticache_subnet_group", "aws_elasticache_parameter_group", "aws_eks_addon", "aws_eks_access_",
	"aws_lambda_permission", "aws_apigatewayv2_stage", "aws_apigatewayv2_route", "aws_apigatewayv2_integration",
	"aws_cloudfront_response_headers_policy", "aws_cloudfront_origin_access_control", "aws_cloudfront_cache_policy",
	"aws_sqs_queue_", "aws_sns_topic_", "aws_ecr_lifecycle_policy", "aws_service_discovery_service",
	"aws_cloudwatch_log_resource_policy", "aws_appautoscaling_", "aws_vpc_dhcp_", "aws_main_route_table",
	"aws_network_acl", "aws_eip_association",
	"random_", "null_", "terraform_data", "time_", "tls_", "local_", "kubernetes_", "kubectl_", "helm_",
	"google_service_account", "google_project_iam", "google_compute_firewall", "google_compute_network",
	"google_compute_subnetwork", "google_secret_manager_secret_version", "google_secret_manager_secret_iam",
	"google_cloud_run_v2_service_iam", "google_kms_key_ring", "google_kms_crypto_key_iam", "google_sql_user",
	"google_sql_database", "google_compute_url_map", "google_compute_target_http", "google_compute_ssl_policy",
	"google_compute_managed_ssl_certificate", "google_compute_backend_bucket", "google_pubsub_subscription",
	"google_service_networking_connection", "google_storage_bucket_iam", "google_project_service",
}

// Cost is the estimated running cost of a plan.
type Cost struct {
	Source       string     `json:"source"` // "built-in estimate" or "infracost estimate"
	Basis        string     `json:"basis"`  // e.g. "approx., us-east-1 on-demand, 2026-12-04"
	Region       string     `json:"region"`
	Destroy      bool       `json:"destroy"`     // the plan only deletes: the amounts are what stops
	MonthlyUSD   float64    `json:"monthly_usd"` // running after the apply (destroy: what stops)
	DailyUSD     float64    `json:"daily_usd"`
	RemovedUSD   float64    `json:"removed_monthly_usd,omitempty"` // monthly cost of resources a deploy plan deletes
	Infracost    string     `json:"infracost,omitempty"`           // Infracost's total, e.g. "12.34 USD/month" (preferred)
	Lines        []CostLine `json:"breakdown"`
	NotEstimated []string   `json:"not_estimated,omitempty"` // "type ×n" the table does not know
	Assumptions  []string   `json:"assumptions"`
}

// CostLine is the cost of one kind of resource.
type CostLine struct {
	Type       string  `json:"type"`
	Label      string  `json:"label"`
	Count      int     `json:"count"`
	MonthlyUSD float64 `json:"monthly_usd"`
	Basis      string  `json:"basis"` // how it was priced, e.g. "5 tasks × 0.25 vCPU / 0.5 GB ARM64"
	Usage      bool    `json:"usage_based,omitempty"`
}

// DailyUSD is the line's cost per day.
func (l CostLine) DailyUSD() float64 { return daily(l.MonthlyUSD) }

func daily(monthly float64) float64 { return monthly * hoursDay / hoursMonth }

// EstimateCost prices the resources of a `terraform show -json` plan: the resources that run
// after the apply, or, for a plan that only deletes, the resources that stop.
func EstimateCost(planJSON []byte, region string) (*Cost, error) {
	var p tfjson.Plan
	if err := p.UnmarshalJSON(planJSON); err != nil {
		return nil, fmt.Errorf("parse plan: %w", err)
	}
	if region == "" {
		region = "us-east-1"
	}
	mult, known := regionMultiplier[region]
	if !known {
		mult = 1.0
	}
	c := &Cost{Source: "built-in estimate", Region: region, Basis: "approx., us-east-1 on-demand, " + PriceDate}
	var keep, gone []res
	destroy := true
	for _, rc := range p.ResourceChanges {
		if rc.Mode != tfjson.ManagedResourceMode || rc.Change == nil {
			continue
		}
		a := rc.Change.Actions
		switch {
		case a.Delete():
			gone = append(gone, res{rc.Address, rc.Type, rc.ModuleAddress, asMap(rc.Change.Before)})
		case a.Create(), a.Update(), a.Replace(), a.NoOp():
			destroy = destroy && a.NoOp()
			keep = append(keep, res{rc.Address, rc.Type, rc.ModuleAddress, asMap(rc.Change.After)})
		}
	}
	c.Destroy = destroy && len(gone) > 0
	e := &estimator{mult: mult}
	if c.Destroy {
		e.price(gone)
	} else {
		e.price(keep)
		removed := &estimator{mult: mult}
		removed.price(gone)
		c.RemovedUSD = round2(removed.total())
	}
	c.Lines, c.NotEstimated = e.lines(), e.unknownList()
	c.MonthlyUSD = round2(e.total())
	c.DailyUSD = round2(daily(c.MonthlyUSD))
	c.Assumptions = []string{
		"AWS us-east-1 on-demand list prices compiled " + PriceDate + "; approximate (no tax, free tier, Savings Plans or data transfer).",
		"730 hours per month; per day = monthly × 24 / 730.",
		"NAT gateway: hourly charge only; data processing ($0.045/GB) excluded.",
		"Load balancers: hourly charge plus a 1 LCU baseline; extra LCUs from traffic excluded.",
		"Usage-based services (Lambda, API Gateway, DynamoDB on-demand, CloudFront, S3, SQS, SNS, CloudWatch Logs, ECR) are counted at $0 fixed.",
	}
	if !known {
		c.Assumptions = append(c.Assumptions, fmt.Sprintf("Region %s is not in the price table: us-east-1 prices used (multiplier 1.0).", region))
	}
	c.Assumptions = append(c.Assumptions, e.notes...)
	return c, nil
}

// UseInfracost records Infracost's total ("12.34 USD/month"); it is preferred when it parses.
func (c *Cost) UseInfracost(monthly string) {
	if _, ok := parseMonthly(monthly); ok {
		c.Infracost, c.Source = monthly, "infracost estimate"
	}
}

// Total is the preferred monthly and daily total (Infracost when it produced one).
func (c *Cost) Total() (monthly, perDay float64) {
	if v, ok := parseMonthly(c.Infracost); ok {
		return v, daily(v)
	}
	return c.MonthlyUSD, c.DailyUSD
}

// Label names the source: "infracost estimate" or "built-in estimate (approx., us-east-1 on-demand, <date>)".
func (c *Cost) Label() string {
	if c.Infracost != "" {
		return "infracost estimate"
	}
	return c.Source + " (" + c.Basis + ")"
}

// Summary is the one-line cost: "~$4.43/day · $134.84/month (built-in estimate)", or for a
// destroy plan "stops ~$4.43/day · $134.84/month (built-in estimate)".
func (c *Cost) Summary() string {
	m, d := c.Total()
	s := fmt.Sprintf("~$%.2f/day · $%.2f/month (%s)", d, m, c.Source)
	if c.Destroy {
		s = "stops " + s
	}
	return s
}

// Top is the biggest cost drivers, e.g. "top: NAT gateway $1.08/day, ALB $1.46/day" ("" when none).
func (c *Cost) Top(n int) string {
	var parts []string
	for _, l := range c.TopLines(n) {
		parts = append(parts, fmt.Sprintf("%s $%.2f/day", l.Label, l.DailyUSD()))
	}
	if len(parts) == 0 {
		return ""
	}
	return "top: " + strings.Join(parts, ", ")
}

// TopLines is the n most expensive lines with a cost.
func (c *Cost) TopLines(n int) []CostLine {
	var out []CostLine
	for _, l := range c.Lines {
		if l.MonthlyUSD > 0 && len(out) < n {
			out = append(out, l)
		}
	}
	return out
}

// parseMonthly reads Infracost's "12.3456 USD/month".
func parseMonthly(s string) (float64, bool) {
	f := strings.Fields(s)
	if len(f) == 0 {
		return 0, false
	}
	v, err := strconv.ParseFloat(f[0], 64)
	return v, err == nil
}

type res struct {
	addr, typ, module string
	attrs             map[string]any
}

type estimator struct {
	mult    float64
	byKey   map[string]*CostLine
	unknown map[string]int
	notes   []string
}

func (e *estimator) add(typ, label string, monthly float64, basis string, usage bool) {
	e.addN(typ, label, 1, monthly, basis, usage)
}

// addN adds count units (resources, tasks or nodes) costing monthly in total.
func (e *estimator) addN(typ, label string, count int, monthly float64, basis string, usage bool) {
	if e.byKey == nil {
		e.byKey = map[string]*CostLine{}
	}
	k := typ + "|" + label
	l := e.byKey[k]
	if l == nil {
		l = &CostLine{Type: typ, Label: label, Basis: basis, Usage: usage}
		e.byKey[k] = l
	} else if l.Basis != basis && !strings.Contains(l.Basis, basis) {
		l.Basis += "; " + basis
	}
	l.Count += count
	l.MonthlyUSD += monthly * e.mult
}

func (e *estimator) hourly(typ, label string, perHour float64, basis string) {
	e.add(typ, label, perHour*hoursMonth, basis, false)
}

func (e *estimator) skip(typ string) {
	if e.unknown == nil {
		e.unknown = map[string]int{}
	}
	e.unknown[typ]++
}

func (e *estimator) note(f string, a ...any) { e.notes = append(e.notes, fmt.Sprintf(f, a...)) }

func (e *estimator) total() float64 {
	t := 0.0
	for _, l := range e.byKey {
		t += l.MonthlyUSD
	}
	return t
}

// lines sorts by cost (highest first), then label.
func (e *estimator) lines() []CostLine {
	var out []CostLine
	for _, l := range e.byKey {
		l.MonthlyUSD = round2(l.MonthlyUSD)
		out = append(out, *l)
	}
	sort.Slice(out, func(i, j int) bool {
		if out[i].MonthlyUSD != out[j].MonthlyUSD {
			return out[i].MonthlyUSD > out[j].MonthlyUSD
		}
		return out[i].Label < out[j].Label
	})
	return out
}

func (e *estimator) unknownList() []string {
	var out []string
	for t, n := range e.unknown {
		out = append(out, fmt.Sprintf("%s ×%d", t, n))
	}
	sort.Strings(out)
	return out
}

// price adds every resource to the estimate.
func (e *estimator) price(rs []res) {
	// Task definitions are priced through the services that run them.
	tds := map[string][]map[string]any{}
	var allTDs []map[string]any
	for _, r := range rs {
		if r.typ == "aws_ecs_task_definition" {
			tds[r.module] = append(tds[r.module], r.attrs)
			allTDs = append(allTDs, r.attrs)
		}
	}
	for _, r := range rs {
		a := r.attrs
		switch r.typ {
		case "aws_ecs_service":
			e.ecsService(r, findTaskDef(a, tds[r.module], allTDs))
		case "aws_nat_gateway":
			e.hourly(r.typ, "NAT gateway", natGatewayHour, fmt.Sprintf("$%.3f/h (data processing excluded)", natGatewayHour))
		case "aws_lb", "aws_alb":
			if str(a, "load_balancer_type") == "network" {
				e.hourly(r.typ, "NLB", nlbHour+nlcuHour, fmt.Sprintf("$%.4f/h + 1 NLCU", nlbHour))
			} else {
				e.hourly(r.typ, "ALB", albHour+lcuHour, fmt.Sprintf("$%.4f/h + 1 LCU baseline", albHour))
			}
			// An internet-facing load balancer holds one public IPv4 address per subnet (AZ), billed like any
			// other public IPv4. Subnets are often unknown at plan time; a load balancer needs at least two.
			if internal, _ := a["internal"].(bool); !internal {
				n := 2
				if l, ok := a["subnets"].([]any); ok && len(l) > n {
					n = len(l)
				}
				for i := 0; i < n; i++ {
					e.hourly(r.typ, "Public IPv4 (internet-facing load balancer)", publicIPv4Hour,
						fmt.Sprintf("$%.3f/h per address, one per subnet (at least 2)", publicIPv4Hour))
				}
			}
		case "aws_eip":
			e.hourly(r.typ, "Elastic IP (public IPv4)", publicIPv4Hour, fmt.Sprintf("$%.3f/h", publicIPv4Hour))
		case "aws_eks_cluster":
			e.hourly(r.typ, "EKS control plane", eksControlHour, fmt.Sprintf("$%.2f/h", eksControlHour))
		case "aws_db_instance":
			e.rds(r)
		case "aws_elasticache_replication_group", "aws_elasticache_cluster":
			e.cache(r)
		case "aws_instance":
			e.ec2(r.typ, str(a, "instance_type"), 1)
		case "aws_eks_node_group":
			n := 1.0
			if sc := block(a, "scaling_config"); sc != nil {
				if v, ok := num(sc, "desired_size"); ok {
					n = v
				}
			}
			it := ""
			if l, ok := a["instance_types"].([]any); ok && len(l) > 0 {
				it, _ = l[0].(string)
			}
			if it == "" {
				it = "t3.medium" // the EKS default
			}
			e.ec2(r.typ, it, n)
		case "aws_ebs_volume":
			size, _ := num(a, "size")
			rate, t := gp3GBMonth, "gp3"
			if str(a, "type") == "gp2" {
				rate, t = gp2GBMonth, "gp2"
			}
			e.add(r.typ, "EBS volume", size*rate, fmt.Sprintf("%s $%.2f/GB-month", t, rate), false)
		case "aws_secretsmanager_secret":
			e.add(r.typ, "Secrets Manager secret", secretMonth, fmt.Sprintf("$%.2f/secret-month", secretMonth), false)
		case "aws_kms_key":
			e.add(r.typ, "KMS key", kmsKeyMonth, fmt.Sprintf("$%.2f/key-month", kmsKeyMonth), false)
		case "aws_service_discovery_private_dns_namespace":
			e.add(r.typ, "Cloud Map private namespace", privateZoneMonth, fmt.Sprintf("$%.2f/hosted zone-month", privateZoneMonth), false)
		case "aws_vpc_endpoint":
			if strings.EqualFold(str(a, "vpc_endpoint_type"), "Interface") {
				azs := 1.0
				if l, ok := a["subnet_ids"].([]any); ok && len(l) > 0 {
					azs = float64(len(l))
				}
				e.hourly(r.typ, "VPC interface endpoint", vpcEndpointAZ*azs, fmt.Sprintf("$%.2f/h per AZ", vpcEndpointAZ))
			}
		case "aws_dynamodb_table":
			if str(a, "billing_mode") == "PROVISIONED" {
				e.skip(r.typ + " (provisioned)")
			} else {
				e.add(r.typ, "DynamoDB table", 0, "usage-based (on-demand)", true)
			}
		default:
			if why, ok := usageBased[r.typ]; ok {
				e.add(r.typ, usageLabel(r.typ), 0, "usage-based ("+why+")", true)
			} else if !free(r.typ) {
				e.skip(r.typ)
			}
		}
	}
}

func usageLabel(typ string) string {
	return strings.ReplaceAll(strings.TrimPrefix(strings.TrimPrefix(typ, "aws_"), "google_"), "_", " ")
}

func free(typ string) bool {
	if typ == "aws_vpc" || typ == "aws_vpc_endpoint_route_table_association" {
		return true
	}
	for _, p := range freePrefixes {
		if strings.HasPrefix(typ, p) {
			return true
		}
	}
	return false
}

// findTaskDef matches a service to its task definition: by family in the service's
// task_definition, then the only one in the same module, then the only one in the plan.
func findTaskDef(svc map[string]any, sameModule, all []map[string]any) map[string]any {
	if ref := str(svc, "task_definition"); ref != "" {
		for _, td := range all {
			if f := str(td, "family"); f != "" && (ref == f || strings.Contains(ref, "/"+f+":") || strings.HasPrefix(ref, f+":")) {
				return td
			}
		}
	}
	if len(sameModule) == 1 {
		return sameModule[0]
	}
	if len(all) == 1 {
		return all[0]
	}
	return nil
}

func (e *estimator) ecsService(r res, td map[string]any) {
	a := r.attrs
	lt := str(a, "launch_type")
	if lt == "EC2" || lt == "EXTERNAL" {
		e.add(r.typ, "ECS service (on EC2 capacity)", 0, "runs on instances priced separately", false)
		return
	}
	if td == nil {
		e.skip(r.typ + " (task size unknown)")
		return
	}
	n, ok := num(a, "desired_count")
	if !ok {
		n = 1
		e.note("%s: desired_count unknown at plan time, assumed 1.", r.addr)
	}
	cpu, _ := num(td, "cpu")
	mem, _ := num(td, "memory")
	vcpu, gb := cpu/1024, mem/1024
	arch := "X86_64"
	if rp := block(td, "runtime_platform"); rp != nil && strings.EqualFold(str(rp, "cpu_architecture"), "ARM64") {
		arch = "ARM64"
	}
	per := vcpu*fargateVCPUHour[arch] + gb*fargateGBHour[arch]
	label := "ECS Fargate tasks (x86)"
	if arch == "ARM64" {
		label = "ECS Fargate tasks (ARM64)"
	}
	if spot(a) {
		e.note("%s uses Fargate Spot: priced at on-demand rates (upper bound).", r.addr)
	}
	// Counted in tasks, not services.
	e.addN(r.typ, label, int(n), n*per*hoursMonth, fmt.Sprintf("%g vCPU / %g GB per task at $%.5f/vCPU-h + $%.5f/GB-h", vcpu, gb, fargateVCPUHour[arch], fargateGBHour[arch]), false)
}

func spot(svc map[string]any) bool {
	if l, ok := svc["capacity_provider_strategy"].([]any); ok {
		for _, x := range l {
			if m, ok := x.(map[string]any); ok && str(m, "capacity_provider") == "FARGATE_SPOT" {
				return true
			}
		}
	}
	return false
}

func (e *estimator) rds(r res) {
	a := r.attrs
	class := str(a, "instance_class")
	h, ok := rdsHour[class]
	if !ok {
		e.skip(r.typ + " (" + class + ")")
		return
	}
	azs := 1.0
	if b, _ := a["multi_az"].(bool); b {
		azs = 2
	}
	gb, ok := num(a, "allocated_storage")
	if !ok {
		gb = defaultRDSStorage
	}
	label := "RDS " + class
	if azs == 2 {
		label += " Multi-AZ"
	}
	e.add(r.typ, label, azs*(h*hoursMonth+gb*rdsGBMonth),
		fmt.Sprintf("$%.3f/h + %g GB × $%.3f/GB-month", h, gb, rdsGBMonth), false)
}

func (e *estimator) cache(r res) {
	a := r.attrs
	nt := str(a, "node_type")
	h, ok := cacheHour[nt]
	if !ok {
		e.skip(r.typ + " (" + nt + ")")
		return
	}
	nodes := 1.0
	if v, ok := num(a, "num_cache_clusters"); ok && v > 0 {
		nodes = v
	} else if v, ok := num(a, "num_cache_nodes"); ok && v > 0 {
		nodes = v
	} else if g, ok := num(a, "num_node_groups"); ok && g > 0 {
		rep, _ := num(a, "replicas_per_node_group")
		nodes = g * (rep + 1)
	}
	e.addN(r.typ, "ElastiCache "+nt, int(nodes), nodes*h*hoursMonth, fmt.Sprintf("$%.3f/h per node", h), false)
}

func (e *estimator) ec2(typ, it string, n float64) {
	h, ok := ec2Hour[it]
	if !ok {
		e.skip(typ + " (" + it + ")")
		return
	}
	label := "EC2 " + it
	if typ == "aws_eks_node_group" {
		label = "EKS nodes " + it
	}
	e.addN(typ, label, int(n), n*h*hoursMonth, fmt.Sprintf("$%.4f/h per instance (root volume excluded)", h), false)
}

// ---- plan attribute helpers (values may be missing or unknown at plan time)

func asMap(v any) map[string]any {
	m, _ := v.(map[string]any)
	if m == nil {
		m = map[string]any{}
	}
	return m
}

func str(m map[string]any, k string) string {
	s, _ := m[k].(string)
	return s
}

func num(m map[string]any, k string) (float64, bool) {
	switch v := m[k].(type) {
	case float64:
		return v, true
	case string:
		f, err := strconv.ParseFloat(v, 64)
		return f, err == nil
	}
	return 0, false
}

func block(m map[string]any, k string) map[string]any {
	if l, ok := m[k].([]any); ok && len(l) > 0 {
		b, _ := l[0].(map[string]any)
		return b
	}
	return nil
}

func round2(v float64) float64 {
	f, _ := strconv.ParseFloat(fmt.Sprintf("%.2f", v), 64)
	return f
}
