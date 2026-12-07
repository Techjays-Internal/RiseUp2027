#!/usr/bin/env bash
# Can this account run the GPU host? Read-only.
source "$(dirname "$0")/lib.sh"
TYPE=${1:-g5.xlarge}
q=$(aws service-quotas get-service-quota --service-code ec2 --quota-code L-DB2E81BA --query Quota.Value --output text 2>/dev/null || echo unknown)
echo "Running On-Demand G and VT instances (vCPU quota) in $AWS_REGION: $q   (g5.xlarge needs 4)"
echo "AZs offering $TYPE:"
aws ec2 describe-instance-type-offerings --location-type availability-zone \
  --filters "Name=instance-type,Values=$TYPE" --query 'InstanceTypeOfferings[].Location' --output text
if [[ "$q" != unknown ]] && awk "BEGIN{exit !($q < 4)}"; then
  echo "Quota too low. Request it:"
  echo "  aws service-quotas request-service-quota-increase --service-code ec2 --quota-code L-DB2E81BA --desired-value 8"
  exit 1
fi
