#!/usr/bin/env bash
# Print a short review of a plan JSON: counts, destroys, and the risks worth a second look.
set -euo pipefail
PLAN="${1:?usage: plan-summary.sh plan.json}"

jq -r '
  def acts: .change.actions;
  def is_replace: (acts | index("delete")) and (acts | index("create"));
  [.resource_changes[] | select(acts != ["no-op"] and acts != ["read"])] as $rc |
  "Plan: \([$rc[] | select(acts == ["create"])] | length) to add, " +
  "\([$rc[] | select(acts == ["update"])] | length) to change, " +
  "\([$rc[] | select(acts | index("delete"))] | length) to destroy " +
  "(\([$rc[] | select(is_replace)] | length) of them replaced)",
  "",
  ( [$rc[] | select(acts | index("delete"))] | if length > 0 then
      "DESTROYS:", (.[] | "  - \(.address)\(if is_replace then " (replace)" else "" end)")
    else empty end ),
  ( [ .resource_changes[]
      | select(.change.after != null)
      | . as $r
      | (
          (if ($r.change.after.member? == "allUsers") then "\($r.address): public access (allUsers)" else empty end),
          (if ($r.type == "google_sql_database_instance" and $r.change.after.deletion_protection == false) then "\($r.address): deletion protection OFF" else empty end),
          (if ($r.type == "google_sql_database_instance") then "\($r.address): Cloud SQL tier \($r.change.after.settings[0].tier), \($r.change.after.settings[0].availability_type)" else empty end),
          (if ($r.type == "google_compute_router_nat") then "\($r.address): Cloud NAT (billed hourly)" else empty end),
          (if ($r.type == "google_cloud_run_v2_service") then "\($r.address): min instances \($r.change.after.template[0].scaling[0].min_instance_count // 0), max \($r.change.after.template[0].scaling[0].max_instance_count)" else empty end)
        )
    ] | if length > 0 then "", "WORTH A LOOK:", (.[] | "  - \(.)") else empty end )
' "$PLAN"
