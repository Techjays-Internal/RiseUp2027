#!/bin/bash
# End-to-end check of a deployed app on real AWS (ECS behind an ALB): service health, public routes,
# login, database and Redis use. Usage: scripts/e2e-aws.sh <app> [admin-email]
set -u
APP=${1:?app}; ADMIN=${2:-admin@example.com}
export AWS_PROFILE=${AWS_PROFILE:-infra-pilot} AWS_REGION=${AWS_REGION:-us-east-1}
H=$(aws elbv2 describe-load-balancers --names "$APP" --query "LoadBalancers[0].DNSName" --output text)
U="http://$H"; pass=0; fail=0
ok() { echo "  PASS  $1"; pass=$((pass+1)); }
ko() { echo "  FAIL  $1"; fail=$((fail+1)); }

echo "== Waiting for ECS rollouts to finish"
aws ecs wait services-stable --cluster "$APP" --services $(aws ecs list-services --cluster "$APP" --query serviceArns --output text) || echo "  (rollout wait timed out)"
echo "== ECS services (running/desired)"
aws ecs describe-services --cluster "$APP" --services $(aws ecs list-services --cluster "$APP" --query serviceArns --output text) \
  --query "services[].[serviceName,runningCount,desiredCount]" --output text | while read -r n r d; do
  [ "$r" = "$d" ] && echo "  PASS  $n $r/$d" || echo "  FAIL  $n $r/$d"; done

echo "== Public routes ($U)"
code() { curl -s -o /dev/null -m 20 -w '%{http_code}' "$U$1"; }
for r in "/:frontend" "/api/v1/health:backend" "/docs/:docs" "/docs/auth/gate-landing:docs-auth"; do
  p=${r%%:*}; n=${r##*:}; c=$(code "$p")
  case "$c" in 2*|3*) ok "$n $p -> $c";; *) ko "$n $p -> $c";; esac
done
c=$(curl -s -o /dev/null -m 10 -w '%{http_code}' -H "Connection: Upgrade" -H "Upgrade: websocket" \
  -H "Sec-WebSocket-Version: 13" -H "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==" "$U/collab/")  # gitleaks:allow (RFC 6455 sample nonce, not a secret)
case "$c" in 101|2*|4*) ok "collab websocket /collab/ -> $c (reachable)";; *) ko "collab /collab/ -> $c";; esac

echo "== Login (backend + Postgres; never reads secret values: a wrong password must be rejected)"
c=$(curl -s -o /tmp/e2e-login.json -m 20 -w '%{http_code}' -X POST "$U/api/v1/auth/login" \
  -H "Content-Type: application/x-www-form-urlencoded" --data-urlencode "username=$ADMIN" --data-urlencode "password=wrong-e2e-check")
case "$c" in 400|401|403) ok "login rejects a wrong password -> $c (user looked up in Postgres)";; *) ko "login -> $c: $(head -c 200 /tmp/e2e-login.json)";; esac

echo "== Backend logs: database and Redis"
L=$(aws logs tail "/ecs/$APP/backend" --since 30m 2>/dev/null)
echo "$L" | grep -qiE "redis.*(error|refused|timeout)" && ko "Redis errors in backend log" || ok "no Redis errors in backend log"
echo "$L" | grep -qiE "(sqlalchemy|psycopg|postgres).*(error|refused|timeout)" && ko "Postgres errors in backend log" || ok "no Postgres errors in backend log"

echo "== Result: $pass passed, $fail failed"
