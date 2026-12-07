# Offline plan tests of the scaling inputs (mock providers: no emulator or credentials needed).
mock_provider "aws" {}
mock_provider "random" {}

variables {
  name               = "shop-db"
  engine_version     = "17"
  db_name            = "shop"
  subnet_ids         = ["subnet-a", "subnet-b"]
  security_group_ids = ["sg-1"]
}

run "defaults_fixed_storage_no_replicas" {
  command = plan
  assert {
    condition     = aws_db_instance.this.max_allocated_storage == null && length(aws_db_instance.replica) == 0
    error_message = "defaults must keep fixed storage and no replicas"
  }
  assert {
    condition     = output.storage_autoscaling == false
    error_message = "storage autoscaling must be off by default"
  }
}

run "storage_autoscaling_and_replicas" {
  command = plan
  variables {
    max_allocated_storage  = 100
    read_replica_count     = 2
    replica_instance_class = "db.t4g.small"
  }
  assert {
    condition     = aws_db_instance.this.max_allocated_storage == 100
    error_message = "max_allocated_storage not passed to the instance"
  }
  assert {
    condition     = length(aws_db_instance.replica) == 2 && aws_db_instance.replica[1].identifier == "shop-db-replica-2"
    error_message = "expected two named replicas"
  }
  assert {
    condition     = alltrue([for r in aws_db_instance.replica : r.storage_encrypted && !r.publicly_accessible && r.instance_class == "db.t4g.small"])
    error_message = "replicas must be private, encrypted and sized by replica_instance_class"
  }
}

run "max_not_above_allocated_is_rejected" {
  command = plan
  variables {
    max_allocated_storage = 20
  }
  expect_failures = [aws_db_instance.this]
}
