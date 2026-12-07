# The bucket moved from plain resources into modules/aws/s3-bucket (2026-12-08). These blocks keep
# the same physical resources: the plan shows moves and in-place hardening, never a replacement.
moved {
  from = aws_s3_bucket.week2
  to   = module.bucket.aws_s3_bucket.this
}
moved {
  from = aws_s3_bucket_public_access_block.week2
  to   = module.bucket.aws_s3_bucket_public_access_block.this
}
moved {
  from = aws_s3_bucket_ownership_controls.week2
  to   = module.bucket.aws_s3_bucket_ownership_controls.this
}
moved {
  from = aws_s3_bucket_server_side_encryption_configuration.week2
  to   = module.bucket.aws_s3_bucket_server_side_encryption_configuration.this
}
moved {
  from = aws_s3_bucket_versioning.week2
  to   = module.bucket.aws_s3_bucket_versioning.this
}
moved {
  from = aws_s3_bucket_lifecycle_configuration.week2
  to   = module.bucket.aws_s3_bucket_lifecycle_configuration.this
}
moved {
  from = aws_s3_bucket_policy.week2
  to   = module.bucket.aws_s3_bucket_policy.this
}
