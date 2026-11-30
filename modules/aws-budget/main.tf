# A monthly cost budget for one environment, filtered by its env tag (activate the
# "env" cost allocation tag in Billing once, or the filter matches nothing).
resource "aws_budgets_budget" "this" {
  name         = "${var.name}-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_filter {
    name   = "TagKeyValue"
    values = ["user:${var.tag_key}$${var.tag_value}"]
  }

  dynamic "notification" {
    for_each = toset(var.thresholds_percent)
    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value
      threshold_type             = "PERCENTAGE"
      notification_type          = notification.value > 100 ? "FORECASTED" : "ACTUAL"
      subscriber_email_addresses = var.emails
      subscriber_sns_topic_arns  = var.sns_topic_arns
    }
  }
}
