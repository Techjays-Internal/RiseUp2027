#!/usr/bin/env bash
# start | stop | status of the GPU host (stopped = no GPU charge; the disk is kept).
source "$(dirname "$0")/lib.sh"
IID=$(instance_id); [ -n "$IID" ] || die "no GPU host"
case "${1:-status}" in
  start) aws ec2 start-instances --instance-ids "$IID" >/dev/null; aws ec2 wait instance-status-ok --instance-ids "$IID"; echo "$IID running";;
  stop)  aws ec2 stop-instances --instance-ids "$IID" >/dev/null; aws ec2 wait instance-stopped --instance-ids "$IID"; echo "$IID stopped";;
  status) aws ec2 describe-instances --instance-ids "$IID" --query 'Reservations[0].Instances[0].[InstanceId,InstanceType,State.Name,LaunchTime]' --output text
          aws ssm describe-instance-information --filters "Key=InstanceIds,Values=$IID" --query 'InstanceInformationList[0].PingStatus' --output text;;
esac
