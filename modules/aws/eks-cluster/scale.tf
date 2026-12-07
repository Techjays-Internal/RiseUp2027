# Cluster Autoscaler permissions (EKS Pod Identity) and the metrics-server add-on, both optional.
# Managed node groups already tag their Auto Scaling group for autoscaler auto-discovery
# (k8s.io/cluster-autoscaler/enabled, k8s.io/cluster-autoscaler/<cluster>).
locals {
  autoscaler = var.cluster_autoscaler && var.node_group_enabled
}

resource "aws_iam_role" "cluster_autoscaler" {
  count              = local.autoscaler ? 1 : 0
  name               = "${var.name}-cluster-autoscaler"
  assume_role_policy = data.aws_iam_policy_document.pod_identity_assume.json
  tags               = var.tags
}

# Read-only discovery on any group; resizing only on this cluster's node groups (eks:cluster-name tag).
resource "aws_iam_role_policy" "cluster_autoscaler" {
  count = local.autoscaler ? 1 : 0
  name  = "cluster-autoscaler"
  role  = aws_iam_role.cluster_autoscaler[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "autoscaling:DescribeAutoScalingGroups", "autoscaling:DescribeAutoScalingInstances",
          "autoscaling:DescribeLaunchConfigurations", "autoscaling:DescribeScalingActivities",
          "autoscaling:DescribeTags", "ec2:DescribeImages", "ec2:DescribeInstanceTypes",
          "ec2:DescribeLaunchTemplateVersions", "ec2:GetInstanceTypesFromInstanceRequirements",
        ]
        Resource = "*" # Describe* calls do not support resource-level permissions
      },
      {
        Effect   = "Allow"
        Action   = ["eks:DescribeNodegroup"]
        Resource = "arn:aws:eks:*:*:nodegroup/${var.name}/*"
      },
      {
        Effect    = "Allow"
        Action    = ["autoscaling:SetDesiredCapacity", "autoscaling:TerminateInstanceInAutoScalingGroup"]
        Resource  = "arn:aws:autoscaling:*:*:autoScalingGroup:*:autoScalingGroupName/*"
        Condition = { StringEquals = { "aws:ResourceTag/eks:cluster-name" = var.name } }
      },
    ]
  })
}

resource "aws_eks_pod_identity_association" "cluster_autoscaler" {
  count           = local.autoscaler ? 1 : 0
  cluster_name    = aws_eks_cluster.this.name
  namespace       = "kube-system"
  service_account = "cluster-autoscaler"
  role_arn        = aws_iam_role.cluster_autoscaler[0].arn
  tags            = var.tags
  depends_on      = [aws_eks_addon.pod_identity_agent]
}

resource "aws_eks_addon" "metrics_server" {
  count                       = var.metrics_server && var.node_group_enabled ? 1 : 0
  cluster_name                = aws_eks_cluster.this.name
  addon_name                  = "metrics-server"
  resolve_conflicts_on_create = "OVERWRITE"
  resolve_conflicts_on_update = "OVERWRITE"
  tags                        = var.tags
  depends_on                  = [aws_eks_node_group.this]
}
