# infra-pilot organisation policies, evaluated by Conftest against `terraform show -json <plan>`.
# Each rule covers a gap measured in the scanner evaluation or a team rule.
# Run: conftest test --policy policies/terraform --namespace infrapilot plan.json
package infrapilot

# Modules from the library that accept a customer-managed key.
kms_modules := {"vpc-network", "ecs-service", "rds-database", "elasticache-redis", "secretsmanager-secrets"}

# Resource types whose deletion loses data.
stateful_types := {
	"aws_db_instance", "aws_rds_cluster", "aws_elasticache_replication_group",
	"aws_s3_bucket", "aws_kms_key", "aws_secretsmanager_secret", "aws_dynamodb_table",
}

# Environment variable names that indicate a secret.
secret_name_pattern := `(?i)(password|passwd|secret|token|api[_-]?key|private[_-]?key|credential)`

# ---------------------------------------------------------------- helpers

planned_resources contains r if {
	walk(input.planned_values, [path, r])
	is_object(r)
	r.type
	r.address
	r.values
}

module_calls := object.get(input, ["configuration", "root_module", "module_calls"], {})

library_module(call) := name if {
	src := call.source
	parts := split(src, "/")
	name := parts[count(parts) - 1]
	some cloud in ["modules/aws/", "modules/gcp/"]
	contains(src, cloud)
}

# Customer-managed key inputs: AWS modules take a key ARN, GCP modules a key name.
key_inputs := {"kms_key_arn", "kms_key_name"}

# declares_key_input is true when the module's own variables (from the plan's configuration)
# include a key input, so new library modules are covered without listing them here.
declares_key_input(call, k) if {
	object.get(call, ["module", "variables", k], null) != null
}

declares_key_input(call, "kms_key_arn") if {
	library_module(call) in kms_modules
}

# Spec context passed by infra-pilot (conftest --data): public services and CDN origin buckets.
spec_public_services := s if {
	s := data.infrapilot_spec.public_services
} else := []

spec_cdn_buckets := s if {
	s := data.infrapilot_spec.cdn_origin_buckets
} else := []

named_like(resource_name, spec_name) if resource_name == spec_name

named_like(resource_name, spec_name) if endswith(resource_name, concat("-", ["", spec_name]))

# Workload modules (any cloud/runtime) whose environment inputs are checked for secrets.
env_inputs := {"environment", "env", "env_vars", "environment_variables"}

containers(r) := defs if {
	r.type == "aws_ecs_task_definition"
	defs := json.unmarshal(r.values.container_definitions)
}

# ---------------------------------------------------------------- rules

# IP-001: no privileged containers (not detected by Checkov, Trivy or KICS in the evaluation).
deny contains msg if {
	some r in planned_resources
	some c in containers(r)
	c.privileged == true
	msg := sprintf("IP-001 %s: container %q runs privileged", [r.address, c.name])
}

# IP-002: no plain environment variable that looks like a secret; use the secrets map instead.
deny contains msg if {
	some r in planned_resources
	some c in containers(r)
	some e in object.get(c, "environment", [])
	regex.match(secret_name_pattern, e.name)
	e.value != ""
	msg := sprintf("IP-002 %s: %q in container %q is passed as plain environment; use secrets", [r.address, e.name, c.name])
}

# IP-002 (configuration level): container definitions are often unknown at plan time on a first
# deployment, so the resolved check above cannot see them. Module inputs are known: check literal
# environment maps passed to the ecs-service library module.
deny contains msg if {
	some name, call in module_calls
	library_module(call)
	some input_name in env_inputs
	env := object.get(call, ["expressions", input_name, "constant_value"], {})
	is_object(env)
	some key, value in env
	regex.match(secret_name_pattern, key)
	value != ""
	msg := sprintf("IP-002 module.%s: %q is passed as plain environment; use secrets", [name, key])
}

# IP-011: Tier 3 raw ECS task definitions must have container definitions known at plan time, so
# IP-001/IP-002 and the scanners can inspect them. Otherwise use the ecs-service library module,
# which always sets privileged = false.
deny contains msg if {
	some rc in input.resource_changes
	rc.type == "aws_ecs_task_definition"
	not contains(rc.address, "module.")
	object.get(rc.change, ["after_unknown", "container_definitions"], false) == true
	msg := sprintf("IP-011 %s: container definitions are unknown at plan time and cannot be checked; use the ecs-service library module", [rc.address])
}

# IP-003: every library module that accepts a customer-managed key must receive it.
deny contains msg if {
	some name, call in module_calls
	kind := library_module(call)
	some k in key_inputs
	declares_key_input(call, k)
	not call.expressions[k]
	msg := sprintf("IP-003 module.%s (%s): %s is not set", [name, kind, k])
}

# IP-004: root-module resources are allowed only as Tier 3 raw resources named custom_*
# (written in custom.tf against the live provider schema). Anything else must come from modules.
deny contains msg if {
	some r in object.get(input, ["configuration", "root_module", "resources"], [])
	r.mode == "managed"
	not startswith(r.name, "custom_")
	msg := sprintf("IP-004 %s: root resources must be Tier 3 resources named custom_*; use a library or allowlisted registry module otherwise", [r.address])
}

# Tier 2: public registry namespaces allowed in addition to the internal library.
# Keep in sync with sources.registry_allowlist in infra-pilot.yaml.
registry_allowlist := ["terraform-aws-modules/", "terraform-google-modules/"]

library_source(src) if contains(src, "modules/aws/")

library_source(src) if contains(src, "modules/gcp/")

registry_source(src) if {
	some prefix in registry_allowlist
	startswith(src, prefix)
	count(split(src, "/")) == 3
}

# IP-005: every module call must come from the library (Tier 1) or an allowlisted registry namespace (Tier 2).
deny contains msg if {
	some name, call in module_calls
	not library_source(call.source)
	not registry_source(call.source)
	msg := sprintf("IP-005 module.%s: source %q is neither a library module nor an allowlisted registry module", [name, call.source])
}

# IP-008: registry modules must pin one exact version, so a registry release cannot change the plan silently.
deny contains msg if {
	some name, call in module_calls
	registry_source(call.source)
	not regex.match(`^[0-9]+\.[0-9]+\.[0-9]+$`, object.get(call, "version_constraint", ""))
	msg := sprintf("IP-008 module.%s: registry module %q must pin an exact version (got %q)", [name, call.source, object.get(call, "version_constraint", "")])
}

# IP-009: Tier 3 raw resources are allowed but always surfaced for extra review scrutiny.
warn contains msg if {
	some r in object.get(input, ["configuration", "root_module", "resources"], [])
	r.mode == "managed"
	startswith(r.name, "custom_")
	msg := sprintf("IP-009 %s: Tier 3 raw resource (not from the module library); review with extra scrutiny", [r.address])
}

# IP-010: Tier 2 registry modules are surfaced in the review with their pinned version.
warn contains msg if {
	some name, call in module_calls
	registry_source(call.source)
	msg := sprintf("IP-010 module.%s: Tier 2 registry module %s@%s (external code; check its changelog)", [name, call.source, object.get(call, "version_constraint", "")])
}

# IP-006: no public S3 ACLs (missed by Checkov in the evaluation).
deny contains msg if {
	some r in planned_resources
	r.type == "aws_s3_bucket_acl"
	r.values.acl in {"public-read", "public-read-write", "authenticated-read"}
	msg := sprintf("IP-006 %s: public ACL %q", [r.address, r.values.acl])
}

# IP-007: deleting or replacing stateful resources needs explicit acknowledgement (warn, shown in review).
warn contains msg if {
	some rc in input.resource_changes
	rc.type in stateful_types
	"delete" in rc.change.actions
	msg := sprintf("IP-007 %s: stateful resource will be %v", [rc.address, rc.change.actions])
}

# IP-012 (GCP): Cloud Run services accept traffic from everywhere only when the spec marks
# them public. Internal services use internal ingress.
deny contains msg if {
	some r in planned_resources
	r.type in {"google_cloud_run_v2_service", "google_cloud_run_service"}
	ingress := object.get(r.values, "ingress", "")
	ingress in {"INGRESS_TRAFFIC_ALL", "all"}
	not public_service(r.values.name)
	msg := sprintf("IP-012 %s: ingress %q on a service the spec does not mark public; use INGRESS_TRAFFIC_INTERNAL_ONLY", [r.address, ingress])
}

public_service(resource_name) if {
	some svc in spec_public_services
	named_like(resource_name, svc)
}

# IP-013 (GCP): Cloud Storage buckets enforce public access prevention, except buckets the
# spec uses as a CDN origin.
deny contains msg if {
	some r in planned_resources
	r.type == "google_storage_bucket"
	object.get(r.values, "public_access_prevention", "inherited") != "enforced"
	not cdn_origin_bucket(r.values.name)
	msg := sprintf("IP-013 %s: public_access_prevention must be \"enforced\"", [r.address])
}

cdn_origin_bucket(bucket_name) if {
	some b in spec_cdn_buckets
	named_like(bucket_name, b)
}

# IP-014 (GCP): no allUsers / allAuthenticatedUsers IAM grants, except Cloud Run invoker on
# a public service.
deny contains msg if {
	some r in planned_resources
	contains(r.type, "_iam_")
	some m in iam_members(r.values)
	m in {"allUsers", "allAuthenticatedUsers"}
	not public_invoker(r)
	msg := sprintf("IP-014 %s: grants %s; public IAM grants are only allowed for Cloud Run invokers of public services", [r.address, m])
}

iam_members(v) := {m | some m in object.get(v, "members", [])} | {m | m := object.get(v, "member", ""); m != ""}

public_invoker(r) if {
	startswith(r.type, "google_cloud_run")
	object.get(r.values, "role", "") == "roles/run.invoker"
	some field in ["name", "service"]
	public_service(object.get(r.values, field, ""))
}
