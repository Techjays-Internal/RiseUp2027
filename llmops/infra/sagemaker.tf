# SageMaker training (Week 2, optional cloud run of the fine-tuning pipeline): least-privilege
# execution role and a short-lived, KMS-encrypted log group for the training job logs.

resource "aws_cloudwatch_log_group" "sagemaker_training" {
  name              = "/aws/sagemaker/TrainingJobs"
  retention_in_days = var.log_retention_days
  kms_key_id        = module.kms.key_arn
}

data "aws_iam_policy_document" "sagemaker_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["sagemaker.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }
  }
}

resource "aws_iam_role" "sagemaker_training" {
  name               = "${local.name}-sagemaker-training"
  assume_role_policy = data.aws_iam_policy_document.sagemaker_assume.json
}

data "aws_iam_policy_document" "sagemaker_training" {
  # Prefixes used by pipeline/launch_sagemaker.py. The role never writes elsewhere, so it cannot
  # touch the model registry (models/*, including models/*/PRODUCTION).
  statement {
    sid       = "Bucket"
    actions   = ["s3:ListBucket", "s3:GetBucketLocation"]
    resources = [module.bucket.bucket_arn]
  }
  statement {
    sid     = "ReadInputs"
    actions = ["s3:GetObject"]
    # data/: training channel; code/: sourcedir.tar.gz; checkpoints/: spot resume downloads them.
    resources = [
      "${module.bucket.bucket_arn}/data/*",
      "${module.bucket.bucket_arn}/code/*",
      "${module.bucket.bucket_arn}/checkpoints/*",
    ]
  }
  statement {
    sid     = "WriteOutputs"
    actions = ["s3:PutObject"]
    resources = [
      "${module.bucket.bucket_arn}/sagemaker-output/*",
      "${module.bucket.bucket_arn}/checkpoints/*",
    ]
  }
  statement {
    sid       = "BucketKey"
    actions   = ["kms:Decrypt", "kms:GenerateDataKey"]
    resources = [module.kms.key_arn]
  }
  statement {
    sid     = "PullTrainingImage"
    actions = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability"]
    # AWS Deep Learning Containers registry (public AWS-owned account).
    resources = ["arn:aws:ecr:${data.aws_region.current.region}:763104351884:repository/pytorch-training"]
  }
  statement {
    sid       = "EcrToken"
    actions   = ["ecr:GetAuthorizationToken"] # account-level action: no resource-level scoping exists
    resources = ["*"]
  }
  statement {
    sid       = "Logs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"]
    resources = ["${aws_cloudwatch_log_group.sagemaker_training.arn}:*"]
  }
  statement {
    sid       = "Metrics"
    actions   = ["cloudwatch:PutMetricData"] # no resource-level scoping; limited by namespace
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "cloudwatch:namespace"
      values   = ["/aws/sagemaker/TrainingJobs"]
    }
  }
}

resource "aws_iam_role_policy" "sagemaker_training" {
  name   = "training"
  role   = aws_iam_role.sagemaker_training.id
  policy = data.aws_iam_policy_document.sagemaker_training.json
}
