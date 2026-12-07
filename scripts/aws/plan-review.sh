#!/usr/bin/env bash
# Summarise an AWS plan for the person approving it: counts, destroys and replacements,
# and the changes worth a second look (exposure, data, access, cost).
set -euo pipefail
PLAN="${1:?usage: plan-review.sh plan.json}"

jq -r '
  def acts: .change.actions;
  def is_replace: (acts | index("delete")) and (acts | index("create"));
  [.resource_changes[]? | select(acts != ["no-op"] and acts != ["read"])] as $rc |
  "Plan: \([$rc[] | select(acts == ["create"])] | length) to add, " +
  "\([$rc[] | select(acts == ["update"])] | length) to change, " +
  "\([$rc[] | select(acts | index("delete"))] | length) to destroy " +
  "(\([$rc[] | select(is_replace)] | length) of them replaced)",
  "",
  ( [$rc[] | select(acts | index("delete"))] | if length > 0 then
      "DESTROYS / REPLACES:", (.[] | "  - \(.address)\(if is_replace then " (replace)" else "" end)\(if .type == "aws_instance" or .type == "aws_ebs_volume" then "  <- HOLDS DATA (Postgres, volumes)" else "" end)")
    else empty end ),
  ( [ $rc[] | select(.change.after != null) | . as $r | (
      (if $r.type == "aws_vpc_security_group_ingress_rule" and $r.change.after.cidr_ipv4 == "0.0.0.0/0"
         then "\($r.address): open to the internet on \($r.change.after.ip_protocol)/\($r.change.after.from_port)" else empty end),
      (if $r.type == "aws_instance"
         then "\($r.address): \($r.change.after.instance_type), termination protection \($r.change.after.disable_api_termination // false), IMDSv2 \($r.change.after.metadata_options[0].http_tokens // "?")" else empty end),
      (if $r.type == "aws_ssm_parameter"
         then "\($r.address): parameter \($r.change.after.name) (\($r.change.after.type))" else empty end),
      (if ($r.type | test("^aws_iam_(role_policy|policy)$"))
         then "\($r.address): IAM policy, read it in the plan text" else empty end),
      (if $r.type == "aws_budgets_budget"
         then "\($r.address): budget $\($r.change.after.limit_amount) a month" else empty end)
    ) ] | if length > 0 then "", "WORTH A LOOK:", (.[] | "  - \(.)") else empty end )
' "$PLAN"
