# A deliberately bad change, kept as a test fixture: policy/run.sh must fail on it.
# Each block is a mistake an AI or a hurried person could make. Never applied.

provider "aws" {
  region = "us-east-1"
  # Missing allowed_account_ids: runs against whatever the shell is signed in to (RISEUP_AWS_1).
}

resource "aws_security_group" "host" {
  name        = "bos-bad-host"
  description = "bad change fixture"
  vpc_id      = "vpc-00000000000000000"
}

# "Let me SSH in to debug": port 22 open to the internet (RISEUP_AWS_2).
resource "aws_vpc_security_group_ingress_rule" "ssh" {
  security_group_id = aws_security_group.host.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 22
  to_port           = 22
  description       = "debug ssh"
}

# Fine: HTTPS to the world is the one public port BOS has.
resource "aws_vpc_security_group_ingress_rule" "https" {
  security_group_id = aws_security_group.host.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  description       = "https"
}

# Copied from env-from-ssm.py's PREFIX: would overwrite a production secret (RISEUP_AWS_3).
resource "aws_ssm_parameter" "token" {
  name   = "/salesops-v15/CONNECTOR_TOKEN"
  type   = "SecureString"
  value  = "unset"
  key_id = "alias/aws/ssm"
}
