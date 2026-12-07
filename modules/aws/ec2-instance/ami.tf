# aws_instance accepts only an AMI ID. "resolve:ssm:<parameter>" (the public Amazon Linux
# parameters, e.g. /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-arm64) works in
# launch templates but fails here with InvalidAMIID.Malformed (first EC2 deploy, 2026-12-05), so the
# parameter is resolved first.
data "aws_ssm_parameter" "ami" {
  count = startswith(var.ami, "resolve:ssm:") ? 1 : 0
  name  = trimprefix(var.ami, "resolve:ssm:")
}

locals {
  ami_id = length(data.aws_ssm_parameter.ami) > 0 ? nonsensitive(data.aws_ssm_parameter.ami[0].value) : var.ami
}
