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
  name               = "${var.name}-dlm"
  assume_role_policy = data.aws_iam_policy_document.assume.json
  tags               = var.tags
}

resource "aws_iam_role_policy_attachment" "dlm" {
  role       = aws_iam_role.dlm.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSDataLifecycleManagerServiceRole"
}

# Same schedules as BOS prod today (docs/AWS-ACCESS.md): daily at 21:30 UTC keep 7, and
# optionally every 4 hours from 01:30 UTC keep 12.
resource "aws_dlm_lifecycle_policy" "this" {
  description        = "${var.name} root disk snapshots"
  execution_role_arn = aws_iam_role.dlm.arn
  state              = "ENABLED"
  tags               = var.tags

  policy_details {
    resource_types = ["VOLUME"]
    target_tags    = { Snapshot = var.target_tag }

    schedule {
      name = "daily"
      create_rule {
        interval      = 24
        interval_unit = "HOURS"
        times         = [var.daily_time_utc]
      }
      retain_rule {
        count = var.daily_keep
      }
      copy_tags = true
      tags_to_add = {
        Purpose = "daily"
      }
    }

    dynamic "schedule" {
      for_each = var.four_hourly_keep > 0 ? [1] : []
      content {
        name = "every-4h"
        create_rule {
          interval      = 4
          interval_unit = "HOURS"
          times         = ["01:30"]
        }
        retain_rule {
          count = var.four_hourly_keep
        }
        copy_tags = true
        tags_to_add = {
          Purpose = "4h"
        }
      }
    }
  }
}
