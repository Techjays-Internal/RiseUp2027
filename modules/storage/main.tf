# The BOS data volume: an encrypted gp3 EBS volume that holds /var/lib/docker (images, build cache and every named
# volume, Postgres included). New in this project; Week 1 kept Postgres on the root disk.
#
# Why a separate volume: replacing the host (a new AMI, a changed instance type that needs a rebuild, a broken boot)
# used to take the database with it. Now the instance can be replaced and the volume re-attached; the compute module
# attaches it and its user data mounts it before Docker starts. DLM snapshots it by its Snapshot tag (backup module).
#
# This module only creates the volume (it needs an AZ, not an instance), so the instance can name the volume in its
# user data without a dependency cycle.

resource "aws_ebs_volume" "data" {
  availability_zone = var.availability_zone
  type              = "gp3"
  size              = var.size_gb
  iops              = var.iops
  throughput        = var.throughput_mbps
  encrypted         = true
  kms_key_id        = var.kms_key_arn
  final_snapshot    = var.final_snapshot

  tags = merge(var.tags, {
    Name     = "${var.name}-data"
    Snapshot = var.snapshot_tag_value
    Purpose  = "docker-data"
  })
}
