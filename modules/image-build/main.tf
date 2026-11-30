# On-demand image build for one environment (D64): an AWS CodeBuild project on Graviton (arm64, the host's
# architecture) that turns a release bundle already in the artifacts bucket into the four BOS images in the
# environment's registry. Not CI/CD: no webhook, no trigger, no schedule. Only scripts/app.sh starts it, after a person
# approved the release (`make app-deploy-<env>` / `make up-<env>`), and it skips images the registry already has.
#
# It runs BOS's own build, unchanged: `docker compose build` on BOS's docker-compose.yml, with the build-time values
# env-from-ssm.py writes on a sandbox host (project name bos-v15, the source folders, analytics off). Runtime settings
# and secrets are not needed to build and are never here: they stay in SSM and are written on the host at deploy time.
# The host then pulls (modules/app-deploy) instead of building, so 4 GB is for running BOS, not for compiling it.

locals {
  repos = ["bos-v1.5", "BOS-SalesOps", "bos-brain-v1.5", "bos-memory-v1.5"]

  script = <<-SH
    RELEASE="$${RELEASE:-none}"
    BUCKET='${var.artifacts_bucket}'
    REGISTRY='${var.registry}'
    PREFIX='${var.repository_prefix}'
    IMAGES='${join(" ", var.images)}'
    REPOS='${join(" ", local.repos)}'
    [[ "$RELEASE" =~ ^r-[0-9]{8}-[0-9a-f]{8}$ ]] || { echo "STOP  RELEASE must look like r-YYYYMMDD-xxxxxxxx (scripts/app.sh sets it)"; exit 2; }
    echo "== BOS images for release $RELEASE"

    missing=""
    for img in $IMAGES; do
      if aws ecr describe-images --repository-name "$PREFIX/$img" --image-ids imageTag="$RELEASE" >/dev/null 2>&1; then
        echo "ok    $img:$RELEASE already in the registry"
      else
        missing="$missing $img"
      fi
    done
    [ -n "$missing" ] || { echo "nothing to build"; exit 0; }

    # Build tooling: the managed image ships Docker; add the compose and buildx plugins only if missing, pinned and
    # checked against the checksums their release publishes.
    plugin() { # plugin <name> <binary url> <checksum url> <name in the checksum file>
      local dir=$HOME/.docker/cli-plugins sum
      mkdir -p "$dir"
      curl -fsSL --retry 3 -o "$dir/docker-$1" "$2"
      sum=$(curl -fsSL --retry 3 "$3" | awk -v f="$4" '$2 == f || $2 == "*" f { print $1 }')
      [ -n "$sum" ] || { echo "no published checksum for $4"; return 1; }
      echo "$sum  $dir/docker-$1" | sha256sum --check --strict
      chmod +x "$dir/docker-$1"
    }
    if ! docker compose version >/dev/null 2>&1; then
      plugin compose "https://github.com/docker/compose/releases/download/${var.compose_version}/docker-compose-linux-aarch64" \
        "https://github.com/docker/compose/releases/download/${var.compose_version}/checksums.txt" "docker-compose-linux-aarch64"
    fi
    if ! docker buildx version >/dev/null 2>&1; then
      plugin buildx "https://github.com/docker/buildx/releases/download/${var.buildx_version}/buildx-${var.buildx_version}.linux-arm64" \
        "https://github.com/docker/buildx/releases/download/${var.buildx_version}/checksums.txt" "buildx-${var.buildx_version}.linux-arm64"
    fi
    docker compose version && docker buildx version

    WORK=$(mktemp -d)
    aws s3 cp --only-show-errors --recursive "s3://$BUCKET/releases/$RELEASE/" "$WORK/release/"
    (cd "$WORK/release" && sha256sum --check --strict SHA256SUMS)
    for repo in $REPOS; do mkdir -p "$WORK/src/$repo" && tar -xzf "$WORK/release/$repo.tar.gz" -C "$WORK/src/$repo"; done
    cd "$WORK/src/bos-v1.5"
    # Build-time values only, exactly as env-from-ssm.py writes them on a sandbox (BOS_ENV=dev) host. The passwords
    # are placeholders that satisfy the compose file's required variables; no image contains them.
    cat >.env <<'BUILDENV'
    COMPOSE_PROJECT_NAME=bos-v15
    SALESOPS_DIR=../BOS-SalesOps
    MC_DIR=../BOS-SalesOps
    MEMORY_DIR=../bos-memory-v1.5
    BRAIN_DIR=../bos-brain-v1.5
    VITE_ANALYTICS_ENABLED=false
    VITE_GA4_MEASUREMENT_ID=
    POSTGRES_PASSWORD=build-only
    MEMORY_DB_PASSWORD=build-only
    SALESOPS_DB_PASSWORD=build-only
    BRAIN_DB_PASSWORD=build-only
    BUILDENV

    # Base images come from Docker Hub; a shared build IP can hit its anonymous rate limit, so one retry.
    docker compose -f docker-compose.yml build || { echo "build failed; retrying once in 60 s"; sleep 60; docker compose -f docker-compose.yml build; }

    aws ecr get-login-password | docker login --username AWS --password-stdin "$REGISTRY"
    for img in $missing; do
      docker tag "bos-v15-$img:v1.5" "$REGISTRY/$PREFIX/$img:$RELEASE"
      docker push --quiet "$REGISTRY/$PREFIX/$img:$RELEASE"
      echo "pushed $PREFIX/$img:$RELEASE"
    done
    echo "images for $RELEASE are in the registry"
  SH
}

resource "aws_cloudwatch_log_group" "build" {
  #checkov:skip=CKV_AWS_338:Sandbox build logs: 30 days is enough to debug a build; a year of retention is cost without use.
  name              = "/aws/codebuild/${var.name}-images"
  retention_in_days = var.log_retention_days
  kms_key_id        = var.kms_key_arn

  tags = var.tags
}

data "aws_iam_policy_document" "assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["codebuild.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [var.account_id]
    }
  }
}

resource "aws_iam_role" "build" {
  name                 = "${var.name}-image-build"
  description          = "CodeBuild: build BOS images from a release bundle and push them to ${var.repository_prefix}/*"
  assume_role_policy   = data.aws_iam_policy_document.assume.json
  permissions_boundary = var.permissions_boundary_arn

  tags = var.tags
}

# Its own logs, and the environment key through the services it uses. No SSM parameter access: secrets are not needed
# to build.
data "aws_iam_policy_document" "build" {
  statement {
    sid       = "OwnLogs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.build.arn}:*"]
  }
  statement {
    sid       = "EnvironmentKeyThroughServices"
    actions   = ["kms:Decrypt", "kms:GenerateDataKey", "kms:DescribeKey"]
    resources = [var.kms_key_arn]
    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["s3.${var.region}.amazonaws.com", "ecr.${var.region}.amazonaws.com", "codebuild.${var.region}.amazonaws.com"]
    }
  }
}

resource "aws_iam_role_policy" "build" {
  name   = "build"
  role   = aws_iam_role.build.id
  policy = data.aws_iam_policy_document.build.json
}

resource "aws_iam_role_policy" "read_releases" {
  name   = "read-release-bundles"
  role   = aws_iam_role.build.id
  policy = var.read_releases_policy_json
}

resource "aws_iam_role_policy" "push_images" {
  name   = "push-images"
  role   = aws_iam_role.build.id
  policy = var.push_policy_json
}

resource "aws_codebuild_project" "images" {
  #checkov:skip=CKV_AWS_316:Privileged mode is how CodeBuild runs a Docker daemon to build images; the build has no secrets and no network path into the VPC.
  name           = "${var.name}-images"
  description    = "Build the BOS images of one release bundle and push them to ${var.repository_prefix}/* (started by scripts/app.sh only)"
  service_role   = aws_iam_role.build.arn
  build_timeout  = var.timeout_minutes
  encryption_key = var.kms_key_arn

  artifacts {
    type = "NO_ARTIFACTS"
  }

  environment {
    type                        = "ARM_CONTAINER"
    compute_type                = var.compute_type
    image                       = var.build_image
    image_pull_credentials_type = "CODEBUILD"
    privileged_mode             = true # a Docker daemon in the build container

    environment_variable {
      name  = "RELEASE"
      value = "none" # scripts/app.sh overrides it per build
    }
  }

  logs_config {
    cloudwatch_logs {
      status     = "ENABLED"
      group_name = aws_cloudwatch_log_group.build.name
    }
    s3_logs {
      status = "DISABLED"
    }
  }

  source {
    type = "NO_SOURCE"
    buildspec = yamlencode({
      version = "0.2"
      phases = {
        build = {
          # One bash script written to a file (quoted: the shell expands nothing) and run with stdin from /dev/null,
          # so no command in it can swallow the rest of the script (D69, as in modules/app-deploy).
          commands = [join("\n", concat(
            ["BOS_SH=$(mktemp)", "cat >\"$BOS_SH\" <<'BOSBUILD'"],
            split("\n", trimspace(local.script)),
            ["BOSBUILD", "bash -euo pipefail \"$BOS_SH\" </dev/null"]
          ))]
        }
      }
    })
  }

  tags = var.tags

  depends_on = [aws_iam_role_policy.build, aws_iam_role_policy.read_releases, aws_iam_role_policy.push_images]
}
