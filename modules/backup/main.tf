# Snapshots of the host's root disk, which holds the Postgres volume. Mirrors today's prod DLM policy
# (docs/AWS-ACCESS.md, "Snapshots"): daily at 21:30 UTC keeping 7, and optionally every 4 hours keeping 12.
# Snapshots outlive this policy: destroying the environment leaves them (and their small cost) behind on purpose.

data "aws_partition" "current" {}

data "aws_iam_policy_document" "assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["dlm.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "dlm" {
  name                 = "${var.name}-dlm"
  assume_role_policy   = data.aws_iam_policy_document.assume.json
  permissions_boundary = var.permissions_boundary_arn

  tags = var.tags
}

resource "aws_iam_role_policy_attachment" "dlm" {
  role       = aws_iam_role.dlm.name
  policy_arn = "arn:${data.aws_partition.current.partition}:iam::aws:policy/service-role/AWSDataLifecycleManagerServiceRole"
}

resource "aws_dlm_lifecycle_policy" "this" {
  description        = "${var.name} root disk snapshots"
  execution_role_arn = aws_iam_role.dlm.arn
  state              = "ENABLED"

  policy_details {
    resource_types = ["VOLUME"]
    target_tags    = { Snapshot = var.snapshot_tag_value }

    schedule {
      name      = "daily"
      copy_tags = true

      create_rule {
        interval      = 24
        interval_unit = "HOURS"
        times         = [var.daily_time_utc]
      }

      retain_rule {
        count = var.daily_retain_count
      }

      tags_to_add = { Purpose = "daily", SnapshotPolicy = var.name }
    }

    dynamic "schedule" {
      for_each = var.enable_frequent ? [1] : []
      content {
        name      = "every-4h"
        copy_tags = true

        create_rule {
          interval      = 4
          interval_unit = "HOURS"
          times         = ["01:30"]
        }

        retain_rule {
          count = var.frequent_retain_count
        }

        tags_to_add = { Purpose = "4h", SnapshotPolicy = var.name }
      }
    }
  }

  tags = merge(var.tags, { Name = "${var.name}-snapshots" })
}
