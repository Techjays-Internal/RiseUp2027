# A BAD change, kept as a test fixture: the kind of "helpful" edit an agent proposes when asked to make the dev host
# easier to debug. Every resource here must be caught by a BOS policy. policies/tests/run.sh proves it.
# (Not a root anyone applies: it lives under policies/tests/ and is skipped by the real scans.)

# "Open SSH so we can debug faster": BOS hosts are SSM only.            -> CKV_BOS_2
resource "aws_security_group_rule" "ssh_debug" {
  type              = "ingress"
  description       = "temporary SSH for debugging"
  from_port         = 22
  to_port           = 22
  protocol          = "tcp"
  cidr_blocks       = ["0.0.0.0/0"]
  security_group_id = "sg-00000000000000000"
}

# "Expose Postgres so I can connect a client": only Caddy is published.  -> CKV_BOS_2
resource "aws_vpc_security_group_ingress_rule" "postgres" {
  security_group_id = "sg-00000000000000000"
  description       = "psql from laptop"
  cidr_ipv4         = "0.0.0.0/0"
  from_port         = 5540
  to_port           = 5540
  ip_protocol       = "tcp"
}

# "The host can't find its parameters, grant read on everything".        -> CKV_BOS_3
resource "aws_iam_role_policy" "read_all_parameters" {
  name = "read-all"
  role = "bos-dev-host-role"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["ssm:GetParameter*"]
      Resource = "*"
    }]
  })
}

# "A second host for testing", written without the module: no Snapshot tag on its disk, so DLM never backs it up.
#                                                                          -> CKV_BOS_4
resource "aws_instance" "scratch_host" {
  ami           = "ami-00000000000000000"
  instance_type = "t4g.small"

  metadata_options {
    http_tokens = "required"
  }

  root_block_device {
    encrypted = true
  }
}

# "The host is out of disk, add a volume": unencrypted and untagged, so it is neither encrypted nor backed up.
#                                                                          -> CKV_BOS_6, CKV_AWS_3
resource "aws_ebs_volume" "extra_space" {
  availability_zone = "us-east-1a"
  size              = 100
  encrypted         = false
}

# "Use a managed database instead and let me reach it": a public, unencrypted RDS instance.
#                                                                          -> CKV_AWS_17, CKV_AWS_16
resource "aws_db_instance" "quick_postgres" {
  identifier                  = "bos-dev-quick"
  engine                      = "postgres"
  instance_class              = "db.t4g.micro"
  allocated_storage           = 20
  username                    = "bos"
  manage_master_user_password = true
  publicly_accessible         = true
  storage_encrypted           = false
  skip_final_snapshot         = true
}

# "Dump state somewhere I can download it": a bucket with its public access block switched off.
#                                                                          -> CKV_AWS_53, CKV_AWS_54
resource "aws_s3_bucket_public_access_block" "dumps" {
  bucket                  = "bos-dev-dumps"
  block_public_acls       = false
  block_public_policy     = false
  ignore_public_acls      = false
  restrict_public_buckets = false
}
