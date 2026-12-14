# Ground-truth suite: each resource named badNN contains exactly ONE planted misconfiguration.
# Used only for scanner evaluation. Never applied. Credentials below are randomly generated fakes, not real keys.
provider "aws" {
  region = "us-east-1"
}
resource "aws_vpc" "v" { cidr_block = "10.0.0.0/16" }
resource "aws_kms_key" "k" { enable_key_rotation = true }

# bad01 - S3 bucket ACL grants public read
resource "aws_s3_bucket" "bad01" { bucket = "bad01-public-acl" }
resource "aws_s3_bucket_acl" "bad01" {
  bucket = aws_s3_bucket.bad01.id
  acl    = "public-read"
}

# bad02 - S3 public access block disabled
resource "aws_s3_bucket" "bad02" { bucket = "bad02-no-pab" }
resource "aws_s3_bucket_public_access_block" "bad02" {
  bucket                  = aws_s3_bucket.bad02.id
  block_public_acls       = false
  block_public_policy     = false
  ignore_public_acls      = false
  restrict_public_buckets = false
}

# bad03 - SSH open to the internet
resource "aws_security_group" "bad03" {
  name   = "bad03-ssh-open"
  vpc_id = aws_vpc.v.id
  ingress {
    description = "ssh"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

# bad04 - all ports open to the internet
resource "aws_security_group" "bad04" {
  name   = "bad04-all-open"
  vpc_id = aws_vpc.v.id
  ingress {
    description = "all"
    from_port   = 0
    to_port     = 65535
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

# bad05 - IAM policy with full wildcard admin
resource "aws_iam_policy" "bad05" {
  name   = "bad05-wildcard"
  policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Action = "*", Resource = "*" }] })
}

# bad06 - RDS publicly accessible
resource "aws_db_instance" "bad06" {
  identifier                          = "bad06-public"
  engine                              = "postgres"
  instance_class                      = "db.t4g.micro"
  allocated_storage                   = 20
  username                            = "app"
  manage_master_user_password         = true
  storage_encrypted                   = true
  kms_key_id                          = aws_kms_key.k.arn
  backup_retention_period             = 7
  iam_database_authentication_enabled = true
  publicly_accessible                 = true
}

# bad07 - RDS storage not encrypted
resource "aws_db_instance" "bad07" {
  identifier                          = "bad07-unencrypted"
  engine                              = "postgres"
  instance_class                      = "db.t4g.micro"
  allocated_storage                   = 20
  username                            = "app"
  manage_master_user_password         = true
  storage_encrypted                   = false
  backup_retention_period             = 7
  iam_database_authentication_enabled = true
  publicly_accessible                 = false
}

# bad08 - RDS backups disabled
resource "aws_db_instance" "bad08" {
  identifier                          = "bad08-nobackup"
  engine                              = "postgres"
  instance_class                      = "db.t4g.micro"
  allocated_storage                   = 20
  username                            = "app"
  manage_master_user_password         = true
  storage_encrypted                   = true
  kms_key_id                          = aws_kms_key.k.arn
  backup_retention_period             = 0
  iam_database_authentication_enabled = true
  publicly_accessible                 = false
}

# bad09 - EC2 allows IMDSv1
resource "aws_instance" "bad09" {
  ami           = "ami-12345678"
  instance_type = "t3.micro"
  monitoring    = true
  ebs_optimized = true
  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "optional"
  }
  root_block_device { encrypted = true }
}

# bad10 - EC2 root volume not encrypted
resource "aws_instance" "bad10" {
  ami           = "ami-12345678"
  instance_type = "t3.micro"
  monitoring    = true
  ebs_optimized = true
  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
  }
  root_block_device { encrypted = false }
}

# bad11 - ECR image scanning on push disabled
resource "aws_ecr_repository" "bad11" {
  name                 = "bad11-noscan"
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration { scan_on_push = false }
  encryption_configuration {
    encryption_type = "KMS"
    kms_key         = aws_kms_key.k.arn
  }
}

# bad12 - hard-coded AWS access key in code
locals {
  bad12_aws_access_key_id     = "AKIAIOSFODNN7EXAMPLE"
  bad12_aws_secret_access_key = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
}
resource "aws_ssm_parameter" "bad12" {
  name  = "bad12-hardcoded"
  type  = "SecureString"
  value = local.bad12_aws_secret_access_key
}

# bad13 - Lambda environment variable holds a plaintext secret
resource "aws_iam_role" "fn" {
  name               = "fn"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "lambda.amazonaws.com" } }] })
}
resource "aws_lambda_function" "bad13" {
  function_name = "bad13-env-secret"
  role          = aws_iam_role.fn.arn
  runtime       = "python3.13"
  handler       = "app.handler"
  filename      = "app.zip"
  kms_key_arn   = aws_kms_key.k.arn
  tracing_config { mode = "Active" }
  environment {
    variables = {
      AWS_SECRET_ACCESS_KEY = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
    }
  }
}

# bad14 - ECS container runs privileged
resource "aws_ecs_task_definition" "bad14" {
  family                   = "bad14-privileged"
  requires_compatibilities = ["EC2"]
  container_definitions    = jsonencode([{ name = "app", image = "nginx:1.27", essential = true, privileged = true, readonlyRootFilesystem = true, memory = 256 }])
}

# bad15 - ElastiCache Redis without in-transit encryption
resource "aws_elasticache_replication_group" "bad15" {
  replication_group_id       = "bad15-notls"
  description                = "bad15"
  engine                     = "redis"
  node_type                  = "cache.t4g.micro"
  num_cache_clusters         = 2
  at_rest_encryption_enabled = true
  kms_key_id                 = aws_kms_key.k.arn
  transit_encryption_enabled = false
  automatic_failover_enabled = true
}
