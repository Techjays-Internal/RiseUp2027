output "bucket" {
  description = "Week 2 data/models/results bucket (also derived by llmops/pipeline from the account ID)."
  value       = module.bucket.bucket_name
}

output "budget_topic_arn" {
  description = "SNS topic that receives the budget alerts; subscribe an email to it."
  value       = aws_sns_topic.budget.arn
}

output "sagemaker_role_arn" {
  description = "Execution role for the SageMaker training job (llmops/pipeline/launch_sagemaker.py)."
  value       = aws_iam_role.sagemaker_training.arn
}

output "kms_key_arn" {
  description = "Customer-managed key for the bucket and the training log group."
  value       = module.kms.key_arn
}
