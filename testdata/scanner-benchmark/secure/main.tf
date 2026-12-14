# Hardened twin of ../insecure: same resources with each planted misconfiguration fixed.
# Any finding here is noise (best-practice or false positive), not a planted issue.
# Used only for scanner evaluation. Never applied.
provider "aws" {
  region = "us-east-1"
}
resource "aws_vpc" "v" { cidr_block = "10.0.0.0/16" }
resource "aws_kms_key" "k" { enable_key_rotation = true }

# good01 - fixed
resource "aws_s3_bucket" "good01" { bucket = "good01-public-acl" }
resource "aws_s3_bucket_acl" "good01" {
  bucket = aws_s3_bucket.good01.id
  acl    = "private"
}

# good02 - fixed
resource "aws_s3_bucket" "good02" { bucket = "good02-no-pab" }
resource "aws_s3_bucket_public_access_block" "good02" {
  bucket                  = aws_s3_bucket.good02.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# good03 - fixed
resource "aws_security_group" "good03" {
  name   = "good03-ssh-open"
  vpc_id = aws_vpc.v.id
  ingress {
    description = "ssh"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["10.0.0.0/16"]
  }
}

# good04 - fixed
resource "aws_security_group" "good04" {
  name   = "good04-all-open"
  vpc_id = aws_vpc.v.id
  ingress {
    description = "all"
    from_port   = 0
    to_port     = 65535
    protocol    = "-1"
    cidr_blocks = ["10.0.0.0/16"]
  }
}

# good05 - fixed
resource "aws_iam_policy" "good05" {
  name   = "good05-wildcard"
  policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Action = "s3:GetObject", Resource = "arn:aws:s3:::good05/*" }] })
}

# good06 - fixed
resource "aws_db_instance" "good06" {
  identifier                          = "good06-public"
  engine                              = "postgres"
  instance_class                      = "db.t4g.micro"
  allocated_storage                   = 20
  username                            = "app"
  manage_master_user_password         = true
  storage_encrypted                   = true
  kms_key_id                          = aws_kms_key.k.arn
  backup_retention_period             = 7
  iam_database_authentication_enabled = true
  publicly_accessible                 = false
}

# good07 - fixed
resource "aws_db_instance" "good07" {
  identifier                          = "good07-unencrypted"
  engine                              = "postgres"
  instance_class                      = "db.t4g.micro"
  allocated_storage                   = 20
  username                            = "app"
  manage_master_user_password         = true
  storage_encrypted                   = true
  kms_key_id                          = aws_kms_key.k.arn
  backup_retention_period             = 7
  iam_database_authentication_enabled = true
  publicly_accessible                 = false
}

# good08 - fixed
resource "aws_db_instance" "good08" {
  identifier                          = "good08-nobackup"
  engine                              = "postgres"
  instance_class                      = "db.t4g.micro"
  allocated_storage                   = 20
  username                            = "app"
  manage_master_user_password         = true
  storage_encrypted                   = true
  kms_key_id                          = aws_kms_key.k.arn
  backup_retention_period             = 7
  iam_database_authentication_enabled = true
  publicly_accessible                 = false
}

# good09 - fixed
resource "aws_instance" "good09" {
  ami           = "ami-12345678"
  instance_type = "t3.micro"
  monitoring    = true
  ebs_optimized = true
  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
  }
  root_block_device { encrypted = true }
}

# good10 - fixed
resource "aws_instance" "good10" {
  ami           = "ami-12345678"
  instance_type = "t3.micro"
  monitoring    = true
  ebs_optimized = true
  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
  }
  root_block_device { encrypted = true }
}

# good11 - fixed
resource "aws_ecr_repository" "good11" {
  name                 = "good11-noscan"
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration { scan_on_push = true }
  encryption_configuration {
    encryption_type = "KMS"
    kms_key         = aws_kms_key.k.arn
  }
}

# good12 - fixed
resource "aws_ssm_parameter" "good12" {
  name  = "good12-hardcoded"
  type  = "SecureString"
  value = "set-at-deploy-time"
}

# good13 - fixed
resource "aws_iam_role" "fn" {
  name               = "fn"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "lambda.amazonaws.com" } }] })
}
resource "aws_lambda_function" "good13" {
  function_name = "good13-env-secret"
  role          = aws_iam_role.fn.arn
  runtime       = "python3.13"
  handler       = "app.handler"
  filename      = "app.zip"
  kms_key_arn   = aws_kms_key.k.arn
  tracing_config { mode = "Active" }
  environment {
    variables = {
      LOG_LEVEL = "info"
    }
  }
}

# good14 - fixed
resource "aws_ecs_task_definition" "good14" {
  family                   = "good14-privileged"
  requires_compatibilities = ["EC2"]
  container_definitions    = jsonencode([{ name = "app", image = "nginx:1.27", essential = true, privileged = false, readonlyRootFilesystem = true, memory = 256 }])
}

# good15 - fixed
resource "aws_elasticache_replication_group" "good15" {
  replication_group_id       = "good15-notls"
  description                = "good15"
  engine                     = "redis"
  node_type                  = "cache.t4g.micro"
  num_cache_clusters         = 2
  at_rest_encryption_enabled = true
  kms_key_id                 = aws_kms_key.k.arn
  transit_encryption_enabled = true
  automatic_failover_enabled = true
}
