#!/bin/bash
# Run on a BOS host through SSM: is the first-boot setup done and are the guardrails real?
PREFIX="$1"; OTHER="$2"
for i in $(seq 1 40); do [ -f /var/log/bos-host-ready ] && break; sleep 10; done
echo "ready:        $(cat /var/log/bos-host-ready 2>/dev/null || echo NOT-YET)"
echo "docker:       $(docker --version)"
echo "compose:      $(docker compose version)"
echo "swap:         $(swapon --show --noheadings)"
echo "memory:       $(free -h | awk '/Mem/{print $2" total, "$7" available"}')"
echo "server.env:"; sed 's/^/              /' /opt/salesops-v15/local/server.env
echo "services:     cloudwatch-agent=$(systemctl is-active amazon-cloudwatch-agent) docker=$(systemctl is-active docker)"
echo "own prefix:   $(aws ssm get-parameters-by-path --region us-east-1 --path "$PREFIX" --query 'length(Parameters)' --output text 2>&1) parameters readable under $PREFIX"
echo "other prefix: $(aws ssm get-parameters-by-path --region us-east-1 --path "$OTHER" --query 'length(Parameters)' --output text 2>&1 | grep -o 'AccessDenied[A-Za-z]*' | head -1 || true) on $OTHER"
echo "IMDSv1:       HTTP $(curl -s -m 2 -o /dev/null -w '%{http_code}' http://169.254.169.254/latest/meta-data/) (401 means a token is required)"
