# Offline plan tests (mock providers: no emulator or credentials needed).
mock_provider "aws" {
  mock_data "aws_partition" {
    defaults = { partition = "aws" }
  }
}

variables {
  name              = "web-dev"
  image_identifier  = "000000000000.dkr.ecr.us-east-1.amazonaws.com/web:1.0.0"
  port              = 3000
  health_check_path = "/api/health"
  runtime_environment_variables = {
    NODE_ENV = "production"
  }
  tags = { managed-by = "infra-pilot", test = "apprunner-service" }
}

run "defaults" {
  command = plan
  assert {
    condition     = aws_apprunner_service.this.health_check_configuration[0].path == "/api/health" && aws_apprunner_service.this.health_check_configuration[0].protocol == "HTTP"
    error_message = "HTTP health check on health_check_path"
  }
  assert {
    condition     = aws_apprunner_service.this.instance_configuration[0].cpu == "1024" && aws_apprunner_service.this.instance_configuration[0].memory == "2048"
    error_message = "default size must be 1024 CPU / 2048 MB"
  }
  assert {
    condition     = aws_apprunner_service.this.source_configuration[0].image_repository[0].image_repository_type == "ECR"
    error_message = "image must come from ECR"
  }
  assert {
    condition     = jsondecode(aws_iam_role.access.assume_role_policy).Statement[0].Principal.Service == "build.apprunner.amazonaws.com"
    error_message = "access role must trust build.apprunner.amazonaws.com"
  }
  assert {
    condition     = aws_iam_role_policy_attachment.access_ecr.policy_arn == "arn:aws:iam::aws:policy/service-role/AWSAppRunnerServicePolicyForECRAccess"
    error_message = "access role must have the ECR access policy"
  }
  assert {
    condition     = jsondecode(aws_iam_role.instance.assume_role_policy).Statement[0].Principal.Service == "tasks.apprunner.amazonaws.com"
    error_message = "instance role must trust tasks.apprunner.amazonaws.com"
  }
  assert {
    condition     = length(aws_iam_role_policy.instance_secrets) == 0 && length(aws_wafv2_web_acl_association.this) == 0
    error_message = "no secret policy and no WAF association by default"
  }
  assert {
    condition     = aws_apprunner_auto_scaling_configuration_version.this.max_size == 3 && aws_apprunner_auto_scaling_configuration_version.this.max_concurrency == 100
    error_message = "default auto scaling changed"
  }
  assert {
    condition     = aws_apprunner_service.this.network_configuration[0].ingress_configuration[0].is_publicly_accessible == false
    error_message = "the service must be private unless publicly_accessible is set (OPS-05)"
  }
}

run "secrets_by_arn_least_privilege" {
  command = plan
  variables {
    kms_key_arn = "arn:aws:kms:us-east-1:000000000000:key/00000000-0000-0000-0000-000000000000"
    runtime_environment_secrets = {
      DATABASE_URL = "arn:aws:secretsmanager:us-east-1:000000000000:secret:web/db-AbCdEf"
      AUTH_SECRET  = "arn:aws:secretsmanager:us-east-1:000000000000:secret:web/auth-AbCdEf:value::"
      API_TOKEN    = "arn:aws:ssm:us-east-1:000000000000:parameter/web-dev/API_TOKEN"
    }
    waf_web_acl_arn = "arn:aws:wafv2:us-east-1:000000000000:regional/webacl/web/00000000-0000-0000-0000-000000000000"
  }
  assert {
    condition = toset(jsondecode(aws_iam_role_policy.instance_secrets[0].policy).Statement[0].Resource) == toset([
      "arn:aws:secretsmanager:us-east-1:000000000000:secret:web/db-AbCdEf",
      "arn:aws:secretsmanager:us-east-1:000000000000:secret:web/auth-AbCdEf",
    ])
    error_message = "secretsmanager:GetSecretValue only on the given secret ARNs (JSON key suffix stripped)"
  }
  assert {
    condition     = jsondecode(aws_iam_role_policy.instance_secrets[0].policy).Statement[1].Resource == ["arn:aws:ssm:us-east-1:000000000000:parameter/web-dev/API_TOKEN"]
    error_message = "ssm:GetParameters only on the given parameter ARNs"
  }
  assert {
    condition     = jsondecode(aws_iam_role_policy.instance_secrets[0].policy).Statement[2].Action == ["kms:Decrypt"]
    error_message = "kms:Decrypt on the given key"
  }
  assert {
    condition     = length(aws_apprunner_service.this.source_configuration[0].image_repository[0].image_configuration[0].runtime_environment_secrets) == 3
    error_message = "secrets must be passed as runtime_environment_secrets"
  }
  assert {
    condition     = length(aws_wafv2_web_acl_association.this) == 1
    error_message = "WAF association when waf_web_acl_arn is set"
  }
  assert {
    condition     = aws_apprunner_service.this.encryption_configuration[0].kms_key == "arn:aws:kms:us-east-1:000000000000:key/00000000-0000-0000-0000-000000000000"
    error_message = "service encrypted with the given key"
  }
}

run "rejects_plaintext_secret_env" {
  command = plan
  variables {
    runtime_environment_variables = { DB_PASSWORD = "not-a-real-value" } # gitleaks:allow (fixture: proves plaintext secrets are rejected)
  }
  expect_failures = [var.runtime_environment_variables]
}

run "rejects_plaintext_api_key_case_insensitive" {
  command = plan
  variables {
    runtime_environment_variables = { stripeApiKey = "not-a-real-value" }
  }
  expect_failures = [var.runtime_environment_variables]
}

run "allowlisted_public_key" {
  command = plan
  variables {
    runtime_environment_variables = { NEXT_PUBLIC_MAPS_KEY = "public-value" }
    plaintext_env_allowlist       = ["NEXT_PUBLIC_MAPS_KEY"]
  }
  assert {
    condition     = aws_apprunner_service.this.source_configuration[0].image_repository[0].image_configuration[0].runtime_environment_variables["NEXT_PUBLIC_MAPS_KEY"] == "public-value"
    error_message = "allowlisted key must pass"
  }
}

run "rejects_secret_value_that_is_not_an_arn" {
  command = plan
  variables {
    runtime_environment_secrets = { DATABASE_URL = "postgres://user:pass@db/app" }
  }
  expect_failures = [var.runtime_environment_secrets]
}

run "rejects_non_ecr_image" {
  command = plan
  variables {
    image_identifier = "docker.io/library/nginx:latest"
  }
  expect_failures = [var.image_identifier]
}
