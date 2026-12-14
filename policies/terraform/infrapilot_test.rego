package infrapilot_test

import data.infrapilot

task(defs) := {"planned_values": {"root_module": {"child_modules": [{"resources": [{
	"address": "module.web.aws_ecs_task_definition.this",
	"type": "aws_ecs_task_definition",
	"values": {"container_definitions": json.marshal(defs)},
}]}]}}}

test_privileged_denied if {
	some msg in infrapilot.deny with input as task([{"name": "app", "privileged": true}])
	startswith(msg, "IP-001")
}

test_unprivileged_allowed if {
	count(infrapilot.deny) == 0 with input as task([{"name": "app", "privileged": false}])
}

test_secret_in_env_denied if {
	some msg in infrapilot.deny with input as task([{"name": "app", "environment": [{"name": "DB_PASSWORD", "value": "x"}]}])
	startswith(msg, "IP-002")
}

test_plain_env_allowed if {
	count(infrapilot.deny) == 0 with input as task([{"name": "app", "environment": [{"name": "LOG_LEVEL", "value": "info"}]}])
}

calls(c) := {"configuration": {"root_module": {"module_calls": c}}}

test_missing_kms_denied if {
	some msg in infrapilot.deny with input as calls({"db": {"source": "../../modules/aws/rds-database", "expressions": {}}})
	startswith(msg, "IP-003")
}

test_kms_present_allowed if {
	count(infrapilot.deny) == 0 with input as calls({"db": {
		"source": "../../modules/aws/rds-database",
		"expressions": {"kms_key_arn": {"references": ["module.kms.key_arn"]}},
	}})
}

test_external_module_denied if {
	some msg in infrapilot.deny with input as calls({"x": {"source": "git::https://example.com/vpc.git", "expressions": {}}})
	startswith(msg, "IP-005")
}

test_root_resource_denied if {
	some msg in infrapilot.deny with input as {"configuration": {"root_module": {"resources": [{"address": "aws_s3_bucket.x", "name": "x", "mode": "managed"}]}}}
	startswith(msg, "IP-004")
}

test_custom_resource_allowed_and_flagged if {
	inp := {"configuration": {"root_module": {"resources": [{"address": "aws_lb.custom_public", "name": "custom_public", "mode": "managed"}]}}}
	count(infrapilot.deny) == 0 with input as inp
	some msg in infrapilot.warn with input as inp
	startswith(msg, "IP-009")
}

test_registry_module_pinned_allowed_and_flagged if {
	inp := calls({"alb": {"source": "terraform-aws-modules/alb/aws", "version_constraint": "10.5.1", "expressions": {}}})
	count(infrapilot.deny) == 0 with input as inp
	some msg in infrapilot.warn with input as inp
	startswith(msg, "IP-010")
}

test_registry_module_unpinned_denied if {
	some msg in infrapilot.deny with input as calls({"alb": {"source": "terraform-aws-modules/alb/aws", "version_constraint": "~> 10.5", "expressions": {}}})
	startswith(msg, "IP-008")
}

test_registry_module_missing_version_denied if {
	some msg in infrapilot.deny with input as calls({"alb": {"source": "terraform-aws-modules/alb/aws", "expressions": {}}})
	startswith(msg, "IP-008")
}

test_registry_module_not_allowlisted_denied if {
	some msg in infrapilot.deny with input as calls({"alb": {"source": "cloudposse/alb/aws", "version_constraint": "1.0.0", "expressions": {}}})
	startswith(msg, "IP-005")
}

test_public_acl_denied if {
	some msg in infrapilot.deny with input as {"planned_values": {"root_module": {"resources": [{
		"address": "aws_s3_bucket_acl.a", "type": "aws_s3_bucket_acl", "values": {"acl": "public-read"},
	}]}}}
	startswith(msg, "IP-006")
}

test_stateful_delete_warns if {
	some msg in infrapilot.warn with input as {"resource_changes": [{
		"address": "module.db.aws_db_instance.this", "type": "aws_db_instance", "change": {"actions": ["delete", "create"]},
	}]}
	startswith(msg, "IP-007")
}

test_secret_env_in_module_input_denied if {
	some msg in infrapilot.deny with input as calls({"backend": {
		"source": "../../../modules/aws/ecs-service",
		"expressions": {"kms_key_arn": {"references": ["module.kms.key_arn"]}, "environment": {"constant_value": {"ADMIN_PASSWORD": "changeme", "LOG_LEVEL": "info"}}},
	}})
	startswith(msg, "IP-002 module.backend")
}

test_plain_module_env_allowed if {
	count(infrapilot.deny) == 0 with input as calls({"backend": {
		"source": "../../../modules/aws/ecs-service",
		"expressions": {"kms_key_arn": {"references": ["module.kms.key_arn"]}, "environment": {"constant_value": {"LOG_LEVEL": "info"}}},
	}})
}

test_unknown_custom_task_definition_denied if {
	some msg in infrapilot.deny with input as {"resource_changes": [{
		"address": "aws_ecs_task_definition.custom_app", "type": "aws_ecs_task_definition",
		"change": {"actions": ["create"], "after_unknown": {"container_definitions": true}},
	}]}
	startswith(msg, "IP-011")
}

test_unknown_module_task_definition_allowed if {
	count(infrapilot.deny) == 0 with input as {"resource_changes": [{
		"address": "module.web.aws_ecs_task_definition.this", "type": "aws_ecs_task_definition",
		"change": {"actions": ["create"], "after_unknown": {"container_definitions": true}},
	}]}
}

gcp_calls(c) := {"configuration": {"root_module": {"module_calls": c}}}

test_gcp_library_module_needs_key_name if {
	some msg in infrapilot.deny with input as gcp_calls({"web": {
		"source": "../../../modules/gcp/cloudrun-service",
		"module": {"variables": {"kms_key_name": {}, "name": {}}},
		"expressions": {},
	}})
	contains(msg, "kms_key_name is not set")
}

test_new_aws_module_with_key_input_needs_key if {
	some msg in infrapilot.deny with input as gcp_calls({"queue": {
		"source": "../../../modules/aws/sqs-queue",
		"module": {"variables": {"kms_key_arn": {}}},
		"expressions": {},
	}})
	contains(msg, "IP-003 module.queue (sqs-queue)")
}

test_module_without_key_input_not_flagged if {
	count(infrapilot.deny) == 0 with input as gcp_calls({"kms": {
		"source": "../../../modules/gcp/kms-key",
		"module": {"variables": {"name": {}}},
		"expressions": {},
	}})
}

test_secret_env_in_any_workload_module if {
	some msg in infrapilot.deny with input as gcp_calls({"web": {
		"source": "../../../modules/gcp/cloudrun-service",
		"module": {"variables": {"env": {}}},
		"expressions": {"env": {"constant_value": {"API_TOKEN": "abc"}}},
	}})
	startswith(msg, "IP-002 module.web")
}

run_svc(name, ingress) := {"planned_values": {"root_module": {"resources": [{
	"address": "module.x.google_cloud_run_v2_service.this", "type": "google_cloud_run_v2_service",
	"values": {"name": name, "ingress": ingress},
}]}}}

test_cloud_run_public_ingress_needs_public_spec if {
	some msg in infrapilot.deny with input as run_svc("shop-api", "INGRESS_TRAFFIC_ALL")
		with data.infrapilot_spec as {"public_services": ["web"], "cdn_origin_buckets": []}
	startswith(msg, "IP-012")
}

test_cloud_run_public_ingress_allowed_for_public_service if {
	count(infrapilot.deny) == 0 with input as run_svc("shop-web", "INGRESS_TRAFFIC_ALL")
		with data.infrapilot_spec as {"public_services": ["web"], "cdn_origin_buckets": []}
}

test_cloud_run_internal_ingress_allowed if {
	count(infrapilot.deny) == 0 with input as run_svc("shop-api", "INGRESS_TRAFFIC_INTERNAL_ONLY")
}

gcs(name, pap) := {"planned_values": {"root_module": {"resources": [{
	"address": "module.b.google_storage_bucket.this", "type": "google_storage_bucket",
	"values": {"name": name, "public_access_prevention": pap},
}]}}}

test_gcs_public_access_prevention_required if {
	some msg in infrapilot.deny with input as gcs("shop-uploads", "inherited")
	startswith(msg, "IP-013")
}

test_gcs_enforced_allowed if {
	count(infrapilot.deny) == 0 with input as gcs("shop-uploads", "enforced")
}

test_gcs_cdn_origin_exempt if {
	count(infrapilot.deny) == 0 with input as gcs("shop-assets", "inherited")
		with data.infrapilot_spec as {"public_services": [], "cdn_origin_buckets": ["assets"]}
}

test_public_iam_grant_denied if {
	some msg in infrapilot.deny with input as {"planned_values": {"root_module": {"resources": [{
		"address": "module.b.google_storage_bucket_iam_member.public", "type": "google_storage_bucket_iam_member",
		"values": {"bucket": "shop-uploads", "role": "roles/storage.objectViewer", "member": "allUsers"},
	}]}}}
	startswith(msg, "IP-014")
}

test_public_invoker_on_public_service_allowed if {
	count(infrapilot.deny) == 0 with input as {"planned_values": {"root_module": {"resources": [{
		"address": "module.w.google_cloud_run_v2_service_iam_member.public", "type": "google_cloud_run_v2_service_iam_member",
		"values": {"name": "shop-web", "role": "roles/run.invoker", "member": "allUsers"},
	}]}}}
		with data.infrapilot_spec as {"public_services": ["web"], "cdn_origin_buckets": []}
}

# ---------------------------------------------------------------- IP-015 / IP-016 (AWS IAM)

role_policy(stmts) := {"planned_values": {"root_module": {"child_modules": [{"resources": [{
	"address": "module.gateway.aws_iam_role_policy.task[0]",
	"type": "aws_iam_role_policy",
	"values": {"policy": json.marshal({"Version": "2012-10-17", "Statement": stmts})},
}]}]}}}

model_arn := "arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-micro-v1:0"

test_wildcard_action_denied if {
	some msg in infrapilot.deny with input as role_policy([{"Effect": "Allow", "Action": "*", "Resource": "arn:aws:s3:::b"}])
	startswith(msg, "IP-015")
}

test_service_wildcard_action_denied if {
	some msg in infrapilot.deny with input as role_policy([{"Effect": "Allow", "Action": ["s3:*"], "Resource": "arn:aws:s3:::b/*"}])
	startswith(msg, "IP-015")
}

test_not_action_denied if {
	some msg in infrapilot.deny with input as role_policy([{"Effect": "Allow", "NotAction": ["iam:*"], "Resource": "arn:aws:s3:::b"}])
	contains(msg, "NotAction")
}

test_resource_star_denied if {
	some msg in infrapilot.deny with input as role_policy([{"Effect": "Allow", "Action": ["s3:GetObject"], "Resource": "*"}])
	startswith(msg, "IP-015")
}

test_passrole_on_star_denied if {
	some msg in infrapilot.deny with input as role_policy([{"Effect": "Allow", "Action": "iam:PassRole", "Resource": ["*"]}])
	contains(msg, "iam:PassRole")
}

test_resource_star_allowed_for_actions_without_resource_level_permissions if {
	count(infrapilot.deny) == 0 with input as role_policy([{"Effect": "Allow", "Action": ["ecr:GetAuthorizationToken"], "Resource": "*"}])
}

test_deny_statement_with_star_allowed if {
	count(infrapilot.deny) == 0 with input as role_policy([{"Effect": "Deny", "Action": "*", "Resource": "*"}])
}

test_wildcard_in_module_task_policy_statements_denied if {
	inp := calls({"gateway": {
		"source": "../../../modules/aws/ecs-service",
		"expressions": {
			"kms_key_arn": {"references": ["module.kms.key_arn"]},
			"task_policy_statements": {"constant_value": [{"Effect": "Allow", "Action": ["bedrock:InvokeModel"], "Resource": "*"}]},
		},
	}})
	some m1 in infrapilot.deny with input as inp
	startswith(m1, "IP-015 module.gateway")
	some m2 in infrapilot.deny with input as inp
	startswith(m2, "IP-016 module.gateway")
}

test_bedrock_named_models_allowed if {
	count(infrapilot.deny) == 0 with input as role_policy([{
		"Effect": "Allow",
		"Action": ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
		"Resource": [model_arn, "arn:aws:bedrock:us-east-1:123456789012:inference-profile/us.amazon.nova-pro-v1:0"],
	}])
}

test_bedrock_wildcard_action_denied if {
	some msg in infrapilot.deny with input as role_policy([{"Effect": "Allow", "Action": "bedrock:*", "Resource": model_arn}])
	startswith(msg, "IP-015")
}

test_bedrock_star_resource_denied if {
	some msg in infrapilot.deny with input as role_policy([{"Effect": "Allow", "Action": "bedrock:InvokeModel", "Resource": "*"}])
	startswith(msg, "IP-016")
}

test_bedrock_model_wildcard_denied if {
	some msg in infrapilot.deny with input as role_policy([{
		"Effect": "Allow", "Action": "bedrock:InvokeModel",
		"Resource": "arn:aws:bedrock:us-east-1::foundation-model/*",
	}])
	startswith(msg, "IP-016")
}

test_bedrock_other_resource_type_denied if {
	some msg in infrapilot.deny with input as role_policy([{
		"Effect": "Allow", "Action": "bedrock:InvokeModel",
		"Resource": "arn:aws:bedrock:us-east-1:123456789012:custom-model/x",
	}])
	startswith(msg, "IP-016")
}

# ---------------------------------------------------------------- IP-017 (public load balancers)

alb_plan(name, env, cidr, protocol, call_name) := {
	"planned_values": {"root_module": {"child_modules": [{"resources": [
		{"address": "module.alb.aws_lb.this", "type": "aws_lb", "values": {"name": name, "internal": false, "tags_all": {"environment": env}}},
		{"address": sprintf("module.alb.aws_vpc_security_group_ingress_rule.listener[%q]", [cidr]), "type": "aws_vpc_security_group_ingress_rule", "values": {"cidr_ipv4": cidr}},
		{"address": "module.alb.aws_lb_listener.http", "type": "aws_lb_listener", "values": {"protocol": protocol}},
	]}]}},
	"configuration": {"root_module": {"module_calls": {
		"alb": {"source": "../../../modules/aws/alb-load-balancer", "expressions": {"name": {"constant_value": name}}},
		"svc": {"source": "../../../modules/aws/ecs-service", "expressions": {
			"name": {"constant_value": call_name},
			"kms_key_arn": {"references": ["module.kms.key_arn"]},
			"target_group_arn": {"references": ["module.alb.target_group_arn", "module.alb"]},
		}},
	}}},
}

spec_public(names) := {"public_services": names, "cdn_origin_buckets": []}

test_public_alb_for_public_service_allowed_in_dev if {
	count(infrapilot.deny) == 0 with input as alb_plan("shop-web", "dev", "0.0.0.0/0", "HTTP", "web")
		with data.infrapilot_spec as spec_public(["web"])
}

test_public_alb_linked_by_target_group_allowed if {
	count(infrapilot.deny) == 0 with input as alb_plan("shop", "dev", "0.0.0.0/0", "HTTP", "web")
		with data.infrapilot_spec as spec_public(["web"])
}

test_public_alb_for_private_service_denied if {
	some msg in infrapilot.deny with input as alb_plan("shop-admin", "dev", "0.0.0.0/0", "HTTP", "admin")
		with data.infrapilot_spec as spec_public(["web"])
	contains(msg, "IP-017")
	contains(msg, "no service the spec marks public")
}

test_public_alb_without_tls_denied_outside_dev if {
	some msg in infrapilot.deny with input as alb_plan("shop-web", "prod", "0.0.0.0/0", "HTTP", "web")
		with data.infrapilot_spec as spec_public(["web"])
	contains(msg, "without an HTTPS listener")
}

test_public_alb_with_tls_allowed_outside_dev if {
	count(infrapilot.deny) == 0 with input as alb_plan("shop-web", "prod", "0.0.0.0/0", "HTTPS", "web")
		with data.infrapilot_spec as spec_public(["web"])
}

test_restricted_cidr_alb_allowed_outside_dev if {
	count(infrapilot.deny) == 0 with input as alb_plan("shop-admin", "prod", "203.0.113.10/32", "HTTP", "admin")
		with data.infrapilot_spec as spec_public([])
}
