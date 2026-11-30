output "vpc_id" {
  description = "VPC ID."
  value       = aws_vpc.this.id
}

output "public_subnet_id" {
  description = "The public subnet the host runs in."
  value       = aws_subnet.public.id
}

output "availability_zone" {
  description = "AZ of the public subnet (the host's EBS volume lives here too)."
  value       = aws_subnet.public.availability_zone
}
