# Week 2 (LLMOps) shared resources: the S3 bucket for data, models and results, its encryption key,
# and the SageMaker training role (sagemaker.tf). The cost guardrail is in budget.tf.
# Applied by hand with the engineer's approval; destroyed at the end of Week 2.

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

locals {
  name   = "infra-pilot-week2"
  bucket = "${local.name}-${data.aws_caller_identity.current.account_id}"
}

# Customer-managed key (rotation on) for the bucket and the training log group.
module "kms" {
  source = "../../modules/aws/kms-key"
  name   = local.name
}

# Private, SSE-KMS, TLS-only, versioned bucket: data/, models/, results/. Objects expire after 30 days.
module "bucket" {
  source        = "../../modules/aws/s3-bucket"
  name          = local.bucket
  kms_key_arn   = module.kms.key_arn
  force_destroy = var.force_destroy
  # Working data expires after 30 days; the model registry (models/) is kept, only its old object
  # versions expire. S3 lifecycle filters can only include prefixes, so each expiring prefix is listed.
  lifecycle_rules = concat(
    [for p in ["data/", "code/", "checkpoints/", "sagemaker-output/", "results/"] : {
      id                         = "expire-${trimsuffix(p, "/")}"
      prefix                     = p
      expiration_days            = 30
      noncurrent_expiration_days = 3
    }],
    [{
      id                         = "registry-old-versions"
      prefix                     = "models/"
      noncurrent_expiration_days = 30
    }],
  )
}
