# Container registry for one environment's BOS images (D63): one private ECR repository per image BOS builds
# (memory, brain, salesops, mission-control), written by modules/image-build and read by the host
# (modules/app-deploy). Images are tagged with the release id (r-YYYYMMDD-xxxxxxxx), and tags are immutable, so a
# release always means the same bytes and a rollback is "deploy the previous release id": a pull, no rebuild.
# Public images BOS uses as they are (pgvector, dozzle, docker-socket-proxy) are not mirrored.
#
# Environment-scoped like the artifacts bucket: force_delete, so `make destroy-<env>` removes the repositories and
# their images in the same approved step.

resource "aws_ecr_repository" "this" {
  for_each = toset(var.images)

  name                 = "${var.name}/${each.key}"
  image_tag_mutability = "IMMUTABLE" # a release id always means the same image
  force_delete         = true        # environment-scoped: teardown removes the images with the repository

  image_scanning_configuration {
    scan_on_push = true # basic scan of every pushed image; findings in the console and in scripts/app.sh output
  }

  encryption_configuration {
    encryption_type = "KMS"
    kms_key         = var.kms_key_arn
  }

  tags = merge(var.tags, { Name = "${var.name}/${each.key}" })
}

# Keep the newest images only: enough for a rollback, never an ever-growing bill.
resource "aws_ecr_lifecycle_policy" "this" {
  for_each   = aws_ecr_repository.this
  repository = each.value.name

  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep the newest ${var.keep_images} images"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = var.keep_images
      }
      action = { type = "expire" }
    }]
  })
}

# What the host may do: pull these repositories' images. Nothing else in ECR, no push.
data "aws_iam_policy_document" "pull" {
  statement {
    sid       = "RegistryLogin"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"] # GetAuthorizationToken has no resource-level permissions
  }
  statement {
    sid       = "PullBosImages"
    actions   = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability"]
    resources = [for r in aws_ecr_repository.this : r.arn]
  }
}

# What the image build may do: push to (and inspect) these repositories only.
data "aws_iam_policy_document" "push" {
  statement {
    sid       = "RegistryLogin"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }
  statement {
    sid = "PushBosImages"
    actions = [
      "ecr:BatchCheckLayerAvailability", "ecr:BatchGetImage", "ecr:CompleteLayerUpload", "ecr:DescribeImages",
      "ecr:GetDownloadUrlForLayer", "ecr:InitiateLayerUpload", "ecr:PutImage", "ecr:UploadLayerPart",
    ]
    resources = [for r in aws_ecr_repository.this : r.arn]
  }
}
