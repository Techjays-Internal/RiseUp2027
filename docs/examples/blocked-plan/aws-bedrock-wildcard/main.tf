# Blocked-plan example: the gateway's task role may call ANY Bedrock model.
#   regression = true  (default): what the plan tried
#     1. the module statement names a wildcard model ARN (foundation-model/* in any region), which the
#        ecs-service module's own validation does not catch (it rejects only "*" and service:*);
#     2. a Tier 3 raw policy (custom.tf style) grants bedrock:* on "*", bypassing module validation.
#   regression = false: the baseline, exactly the three named models (as deployments/llm-gateway-demo).

variable "regression" {
  description = "true = the over-broad Bedrock permissions the gates must block; false = the least-privilege baseline."
  type        = bool
  default     = true
}

locals {
  tags = {
    app         = "bedrock-wildcard-demo"
    environment = "dev"
    managed-by  = "infra-pilot"
  }

  bedrock_model_arns = [
    "arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-micro-v1:0",
    "arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-pro-v1:0",
    "arn:aws:bedrock:us-east-1::foundation-model/qwen.qwen3-32b-v1:0",
  ]
  bedrock_resources = var.regression ? ["arn:aws:bedrock:*::foundation-model/*"] : local.bedrock_model_arns
}

module "kms" {
  source = "../../../../modules/aws/kms-key"

  name = "bedrock-wildcard-demo"
  tags = local.tags
}

module "network" {
  source = "../../../../modules/aws/vpc-network"

  name        = "bedrock-wildcard-demo"
  kms_key_arn = module.kms.key_arn
  tags        = local.tags
}

module "ecs_cluster" {
  source = "../../../../modules/aws/ecs-cluster"

  name = "bedrock-wildcard-demo"
  tags = local.tags
}

module "gateway" {
  source = "../../../../modules/aws/ecs-service"

  name               = "gateway"
  cluster_arn        = module.ecs_cluster.arn
  cluster_name       = module.ecs_cluster.name
  image              = "public.ecr.aws/docker/library/nginx:1.27-alpine"
  port               = 4000
  cpu                = 512
  memory             = 1024
  desired_count      = 1
  subnet_ids         = module.network.subnet_ids
  security_group_ids = [module.network.security_group_id]
  namespace_id       = module.network.namespace_id
  kms_key_arn        = module.kms.key_arn
  tags               = local.tags

  task_policy_statements = [
    {
      Effect   = "Allow"
      Action   = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
      Resource = local.bedrock_resources
    }
  ]
}

# Tier 3 raw resource: Bedrock wildcard on the task role (regression only).
resource "aws_iam_role_policy" "custom_bedrock_all" {
  count = var.regression ? 1 : 0
  name  = "bedrock-all"
  role  = element(split("/", module.gateway.task_role_arn), 1)
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = ["bedrock:*"], Resource = "*" }]
  })
}
