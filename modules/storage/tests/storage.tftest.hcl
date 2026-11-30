# terraform test for the storage module: mocked AWS, no cloud account.
#   cd modules/storage && terraform init -backend=false && terraform test

mock_provider "aws" {}

variables {
  name               = "bos-test"
  availability_zone  = "us-east-1a"
  kms_key_arn        = "arn:aws:kms:us-east-1:000000000000:key/00000000-0000-0000-0000-000000000000"
  snapshot_tag_value = "bos-test"
}

run "encrypted_snapshotted_gp3" {
  command = plan

  assert {
    condition     = aws_ebs_volume.data.encrypted && aws_ebs_volume.data.type == "gp3"
    error_message = "The data volume must be encrypted gp3."
  }
  assert {
    condition     = aws_ebs_volume.data.tags["Snapshot"] == "bos-test"
    error_message = "The data volume must carry the Snapshot tag DLM targets."
  }
  assert {
    condition     = aws_ebs_volume.data.final_snapshot
    error_message = "Teardown must leave a final snapshot by default."
  }
}

run "refuses_tiny_volume" {
  command = plan
  variables {
    size_gb = 5
  }
  expect_failures = [var.size_gb]
}
