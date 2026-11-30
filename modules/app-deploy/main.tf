# BOS application delivery onto a host Terraform built: an SSM Command document, run with `make app-preflight-<env>`
# or `make app-deploy-<env>` (scripts/app.sh, a person with sandbox credentials). Not a Terraform provisioner: an
# application deploy is not infrastructure, it must be re-runnable on its own, and a failed deploy must not taint the
# host (DECISIONS.md D37).
#
#   action=preflight  read-only checks that the host is in the state BOS needs: first boot done, server.env, Docker,
#                     the data volume, the sandbox overlay, its own SSM parameters readable, and EVERY other
#                     environment's parameters NOT readable (the per-environment IAM scoping, proven live).
#   action=status     read-only: the preflight checks, then the deployed release and what runs.
#   action=deploy     starts BOS from a release bundle (D58): waits for first boot, the preflight, then download
#                     s3://<artifacts>/releases/<release>/ and check its SHA-256 sums, unpack the four source snapshots
#                     to /opt/salesops-v15/<repo> (the layout BOS's own deploy uses), and as the bos user run BOS's own
#                     steps: scripts/reps.py merge, deploy/aws/env-from-ssm.py, then with a registry (D63) pull the
#                     release's images from ECR and `docker compose up --no-build --wait`, or without one
#                     `docker compose up --build --wait` on the host; then scripts/seed.sh, scripts/preflight.sh. The
#                     previous release is kept (/opt/salesops-v15/local/release.prev.json) and named in a rollback hint
#                     if the deploy fails. Differences from BOS's deploy script, all for the sandbox:
#                     no git (snapshots instead of deploy keys), the sandbox Compose overlay is added to COMPOSE_FILE
#                     (Gmail reader and worker stay off, empty send allowlist), and a hard stop if either runs anyway.

locals {
  script = <<-SH
    set -uo pipefail
    export PATH="$PATH:/snap/bin"   # the AWS CLI is a snap (modules/compute user data)
    ACTION='{{ action }}'
    RELEASE='{{ release }}'
    PREFIX='${var.ssm_prefix}'
    OTHERS='${join(" ", var.other_env_prefixes)}'
    REGION='${var.region}'
    BUCKET='${var.artifacts_bucket == null ? "" : var.artifacts_bucket}'
    MIN_PARAMS=${var.min_parameters}
    EXPECT_DATA=${var.expect_data_volume ? 1 : 0}
    PARALLEL=${var.build_parallelism}
    REGISTRY='${var.registry == null ? "" : var.registry}'
    REPO_PREFIX='${var.repository_prefix == null ? "" : var.repository_prefix}'
    IMAGES='${join(" ", var.images)}'
    ROOT=/opt/salesops-v15
    REPOS="bos-v1.5 BOS-SalesOps bos-brain-v1.5 bos-memory-v1.5"
    SANDBOX_COMPOSE="docker-compose.yml:docker-compose.server.yml:../local/docker-compose.sandbox.yml"
    fail=0
    ok() { echo "ok    $*"; }
    bad() { echo "FAIL  $*"; fail=1; }

    if [ "$ACTION" = deploy ] && [ ! -f /var/lib/bos-bootstrap.done ]; then # a host applied minutes ago (make up-<env>)
      echo "waiting for the host's first boot to finish (up to 15 min)"
      for _ in $(seq 1 90); do [ -f /var/lib/bos-bootstrap.done ] && break; sleep 10; done
    fi
    echo "== BOS host preflight: $(hostname) $(date -u +%FT%TZ)"
    [ -f /var/lib/bos-bootstrap.done ] && ok "first boot finished" || bad "first boot not finished (see /var/log/bos-bootstrap.log)"
    if [ -f $ROOT/local/server.env ]; then
      ok "server.env present: $(tr '\n' ' ' < $ROOT/local/server.env)"
      grep -q "^BOS_SSM_PREFIX=$PREFIX$" $ROOT/local/server.env && ok "server.env names this environment's prefix" || bad "server.env prefix is not $PREFIX"
    else
      bad "no $ROOT/local/server.env: env-from-ssm.py would fall back to production values"
    fi
    [ -f $ROOT/local/docker-compose.sandbox.yml ] && ok "sandbox overlay present (Gmail reader and worker off)" || bad "no sandbox overlay"
    docker compose version >/dev/null 2>&1 && ok "$(docker --version)" || bad "docker compose missing"
    if [ "$EXPECT_DATA" = 1 ]; then
      mountpoint -q /var/lib/docker && ok "data volume mounted at /var/lib/docker ($(df -h --output=size,avail /var/lib/docker | tail -1 | xargs))" || bad "/var/lib/docker is not the data volume"
    fi
    free_gb=$(df -BG --output=avail /var/lib/docker 2>/dev/null | tail -1 | tr -dc 0-9)
    [ "$${free_gb:-0}" -ge 5 ] && ok "$free_gb GB free for images and Postgres" || bad "under 5 GB free: the BOS deploy refuses to build"
    # Count names, not length(Parameters): the CLI pages results (10 per page) and applies --query per page.
    n=$(aws ssm get-parameters-by-path --region "$REGION" --path "$PREFIX" --recursive --query 'Parameters[].Name' --output text 2>/dev/null | wc -w)
    [ "$${n:-0}" -ge "$MIN_PARAMS" ] && ok "reads its own $n parameters under $PREFIX (names only, no values)" || bad "cannot read $MIN_PARAMS parameters under $PREFIX (got $${n:-error})"
    for OTHER in $OTHERS; do
      if err=$(aws ssm get-parameters-by-path --region "$REGION" --path "$OTHER" --max-items 1 2>&1 >/dev/null); then
        bad "CAN read $OTHER: the host role is not scoped to its own environment"
      elif echo "$err" | grep -q AccessDenied; then
        ok "cannot read $OTHER (AccessDenied, as intended)"
      else
        bad "could not test $OTHER: $(echo "$err" | head -1)"
      fi
    done

    if [ "$ACTION" = status ]; then # read-only: the host checks above, then which release runs and what is up
      echo "== Deployed release"
      [ -f $ROOT/local/release.json ] && sed -n '1,4p' $ROOT/local/release.json | sed 's/^/  /' || echo "  none yet"
      echo "== Running services"
      [ -f $ROOT/bos-v1.5/.env ] && sudo -iu bos bash -c "cd $ROOT/bos-v1.5 && docker compose ps" | sed 's/^/  /' || echo "  BOS not deployed"
      [ $fail = 0 ]; exit $?
    fi
    if [ "$ACTION" != deploy ]; then
      [ $fail = 0 ] && echo "preflight: host ready" || { echo "preflight: NOT ready"; exit 1; }
      exit 0
    fi

    # ---------------------------------------------------------------- deploy
    [ $fail = 0 ] || { echo "not deployed: the host preflight failed; nothing changed"; exit 1; }
    [ -n "$BUCKET" ] || { echo "STOP  no artifacts bucket for this environment; nothing changed"; exit 3; }
    [[ "$RELEASE" =~ ^r-[0-9]{8}-[0-9a-f]{8}$ ]] || { echo "STOP  release must look like r-YYYYMMDD-xxxxxxxx (scripts/release.py prints it); nothing changed"; exit 2; }
    LOG=/var/log/bos-deploy-$RELEASE.log
    : >"$LOG"
    echo "== Deploy release $RELEASE (full log on the host: $LOG)"
    rollback_hint() { # the release that ran before this deploy, if any: its images are still in the registry
      prev=$(jq -r .release $ROOT/local/release.prev.json 2>/dev/null || true)
      [ -n "$prev" ] && [ "$prev" != null ] && [ "$prev" != "$RELEASE" ] && echo "to roll back: make app-deploy-${trimprefix(var.name, "bos-")} RELEASE=$prev (redeploys $prev, no rebuild)"
      return 0
    }
    step() { # step <label> <command...>: quiet unless it fails, then the log's tail
      printf '%-34s' "$1"; shift
      if "$@" >>"$LOG" 2>&1; then echo ok; else echo FAILED; echo "--- last 40 lines of $LOG:"; tail -40 "$LOG"; rollback_hint; exit 1; fi
    }
    as_bos() { sudo -iu bos env PATH="/home/bos/.local/bin:/snap/bin:/usr/local/bin:/usr/bin:/bin" COMPOSE_PARALLEL_LIMIT="$PARALLEL" bash -c "cd $ROOT/bos-v1.5 && $1"; }

    STAGE=$(mktemp -d /var/tmp/bos-release.XXXXXX)
    step "download release"            aws s3 cp --only-show-errors --region "$REGION" --recursive "s3://$BUCKET/releases/$RELEASE/" "$STAGE/"
    step "verify SHA-256 sums"         bash -c "cd '$STAGE' && sha256sum --check --strict SHA256SUMS"
    if [ -z "$REGISTRY" ]; then
      step "build tooling (buildx)"    bash -c "docker buildx version || { apt-get update -qq && apt-get install -y -qq docker-buildx; }"
    fi
    unpack() { # the new snapshots side by side first; then swap, keeping the previous release as <repo>.prev
      for repo in $REPOS; do
        rm -rf "$ROOT/$repo.new" && mkdir -p "$ROOT/$repo.new" && tar -xzf "$STAGE/$repo.tar.gz" -C "$ROOT/$repo.new" || return 1
      done
      for repo in $REPOS; do
        rm -rf "$ROOT/$repo.prev"; [ -d "$ROOT/$repo" ] && mv "$ROOT/$repo" "$ROOT/$repo.prev"; mv "$ROOT/$repo.new" "$ROOT/$repo"
        chown -R bos:bos "$ROOT/$repo"
      done
      if [ -f "$ROOT/local/release.json" ]; then cp "$ROOT/local/release.json" "$ROOT/local/release.prev.json"; fi
      cp "$STAGE/manifest.json" "$ROOT/local/release.json" && chown bos:bos "$ROOT/local/release.json"
    }
    step "unpack the four snapshots"   unpack
    step "reps (dev: demo rep only)"   as_bos "uv run --quiet python scripts/reps.py merge"
    step "env files from SSM"          as_bos "python3 deploy/aws/env-from-ssm.py"
    # The sandbox overlay, for this and every later compose command on the host (BOS's COMPOSE_FILE gap, D27, closed
    # without changing BOS code: env-from-ssm.py writes the line, the deploy rewrites it).
    step "add the sandbox overlay"     as_bos "sed -i 's#^COMPOSE_FILE=.*#COMPOSE_FILE=$SANDBOX_COMPOSE#' .env && grep -q '^COMPOSE_FILE=$SANDBOX_COMPOSE$' .env"
    if [ -n "$REGISTRY" ]; then
      # The images were built (modules/image-build) with this host's build values: refuse a host whose .env differs.
      step "images match this host"    as_bos "grep -qx 'COMPOSE_PROJECT_NAME=bos-v15' .env && grep -qx 'VITE_ANALYTICS_ENABLED=false' .env"
      step "registry login"            bash -c "aws ecr get-login-password --region '$REGION' | docker login --username AWS --password-stdin '$REGISTRY'"
      for img in $IMAGES; do # pulled by release id, tagged with the name BOS's compose file runs
        step "pull $img"               bash -c "docker pull -q '$REGISTRY/$REPO_PREFIX/$img:$RELEASE' && docker tag '$REGISTRY/$REPO_PREFIX/$img:$RELEASE' 'bos-v15-$img:v1.5'"
      done
      step "start (no build), wait"    as_bos "docker compose up -d --no-build --remove-orphans --wait"
    else
      step "build images, start, wait" as_bos "docker compose up -d --build --remove-orphans --wait"
    fi
    no_mail() { # hard stop: the Gmail reader and the worker must never run in the sandbox
      running=$(as_bos "docker compose ps --services --status running")
      if echo "$running" | grep -qE '^salesops-(reader|worker)$'; then
        as_bos "docker compose stop salesops-reader salesops-worker" ; return 1
      fi
    }
    step "reader and worker are off"   no_mail
    # Nothing but Caddy is published: seed and preflight reach the services on their container addresses, as BOS's
    # deploy does. jq, not docker's Go templates: SSM reads double braces in a document as its own parameters.
    # Resolved here, as root, and handed to the bos user as plain values: `sudo -i` runs its command through a login
    # shell that expands every $ first, so shell code with $1 in it arrived empty (http://:8000; first live run, D67).
    addr() { docker inspect "$(cd $ROOT/bos-v1.5 && docker compose ps -q "$1")" | jq -r '.[0].NetworkSettings.Networks[].IPAddress' | head -1; }
    MEM=$(addr memory); BRAIN=$(addr brain); SALES=$(addr salesops-api)
    HOST=$(grep -E '^SERVER_HOSTNAME=' $ROOT/bos-v1.5/.env | cut -d= -f2)
    for ip in "$MEM" "$BRAIN" "$SALES"; do # an address is all digits and dots, or the seed would fail obscurely
      [[ "$ip" =~ ^[0-9]+[.][0-9]+[.][0-9]+[.][0-9]+$ ]] || { echo "FAIL  no container address for memory, brain or salesops-api (got '$ip')"; rollback_hint; exit 1; }
    done
    urls="export BOS_MEMORY_URL=http://$MEM:8000 BOS_BRAIN_URL=http://$BRAIN:8000 BOS_SALESOPS_URL=http://$SALES:8090 BOS_MC_URL=https://$HOST"
    echo "services at memory $MEM, brain $BRAIN, salesops-api $SALES"
    step "seed the synthetic demo data" as_bos "$urls && scripts/seed.sh"

    echo "== Running services"
    as_bos "docker compose ps" | sed 's/^/  /'
    echo "== BOS preflight (scripts/preflight.sh --skip-email)"
    as_bos "$urls && scripts/preflight.sh --skip-email" 2>&1 | tail -25 | sed 's/^/  /'
    pf=$${PIPESTATUS[0]}
    HOST=$(grep -E '^SERVER_HOSTNAME=' $ROOT/bos-v1.5/.env | cut -d= -f2)
    code=000
    for _ in $(seq 1 18); do # Caddy may still be fetching its certificate
      code=$(curl -s -o /dev/null -w '%%{http_code}' --max-time 15 "https://$HOST/mc/" || true)
      [ "$code" = 200 ] && break; sleep 10
    done
    echo "== Mission Control over HTTPS (trusted certificate): HTTP $code"
    rm -rf "$STAGE"
    if [ "$code" != 200 ]; then echo "deploy: services up, but Mission Control is not answering over HTTPS"; rollback_hint; exit 1; fi
    [ "$pf" = 0 ] && echo "deploy: release $RELEASE running, BOS preflight green" || echo "deploy: release $RELEASE running; BOS preflight has red checks above (expected in a sandbox for HubSpot)"
  SH
}

resource "aws_ssm_document" "app" {
  name            = "${var.name}-app"
  document_type   = "Command"
  document_format = "JSON"
  target_type     = "/AWS::EC2::Instance"

  content = jsonencode({
    schemaVersion = "2.2"
    description   = "BOS ${var.name}: preflight checks, or start a BOS release (images from the registry, or built here)"
    parameters = {
      action = {
        type          = "String"
        description   = "preflight or status (read-only), or deploy"
        allowedValues = ["preflight", "status", "deploy"]
        default       = "preflight"
      }
      release = {
        type           = "String"
        description    = "Release id from scripts/release.py (deploy only)"
        allowedPattern = "^(none|r-[0-9]{8}-[0-9a-f]{8})$"
        default        = "none"
      }
    }
    mainSteps = [{
      action = "aws:runShellScript"
      name   = "bos"
      inputs = {
        timeoutSeconds = tostring(var.timeout_seconds)
        # SSM runs commands with /bin/sh (dash on Ubuntu). The script is written to a file (quoted heredoc: sh expands
        # nothing) and run by bash with stdin from /dev/null. Not `bash <<heredoc`: then the script IS bash's stdin,
        # and the first command that reads stdin (one inside seed.sh did) swallows the rest of the script, which ends
        # early with exit 0, a false Success (D69).
        runCommand = concat(
          ["BOS_SH=$(mktemp /var/tmp/bos-app.XXXXXX)", "cat >\"$BOS_SH\" <<'BOSSCRIPT'"],
          split("\n", trimspace(local.script)),
          ["BOSSCRIPT", "bash \"$BOS_SH\" </dev/null; BOS_RC=$?; rm -f \"$BOS_SH\"; exit $BOS_RC"]
        )
      }
    }]
  })

  tags = var.tags

  lifecycle {
    precondition {
      condition     = var.registry == null || var.repository_prefix != null
      error_message = "With a registry, repository_prefix is needed too (modules/registry repository_prefix)."
    }
  }
}
