output "cluster_name" {
  description = "Cluster name."
  value       = aws_eks_cluster.this.name
}

output "endpoint" {
  description = "Kubernetes API server endpoint."
  value       = aws_eks_cluster.this.endpoint
}

output "certificate_authority" {
  description = "Base64-encoded cluster CA certificate."
  value       = aws_eks_cluster.this.certificate_authority[0].data
}

output "node_role_arn" {
  description = "IAM role of the worker nodes."
  value       = aws_iam_role.node.arn
}

output "kubeconfig" {
  description = "Kubeconfig for the cluster. Authenticates with `aws eks get-token` (as admin_role_arn when set)."
  sensitive   = true
  depends_on  = [aws_eks_access_policy_association.admin]
  value = yamlencode({
    apiVersion        = "v1"
    kind              = "Config"
    "current-context" = aws_eks_cluster.this.name
    clusters = [{
      name = aws_eks_cluster.this.name
      cluster = {
        server                       = aws_eks_cluster.this.endpoint
        "certificate-authority-data" = aws_eks_cluster.this.certificate_authority[0].data
      }
    }]
    contexts = [{
      name    = aws_eks_cluster.this.name
      context = { cluster = aws_eks_cluster.this.name, user = aws_eks_cluster.this.name }
    }]
    users = [{
      name = aws_eks_cluster.this.name
      user = {
        exec = {
          apiVersion = "client.authentication.k8s.io/v1beta1"
          command    = "aws"
          args = concat(["eks", "get-token", "--cluster-name", aws_eks_cluster.this.name, "--output", "json"],
          var.admin_role_arn == null ? [] : ["--role-arn", var.admin_role_arn])
          env = length(var.kubeconfig_env) == 0 ? null : [for k, v in var.kubeconfig_env : { name = k, value = v }]
        }
      }
    }]
  })
}

output "kubernetes" {
  description = "Connection settings for the kubectl provider: map to local.kubernetes in the root module (the token is issued in providers.tf)."
  value = {
    host                   = aws_eks_cluster.this.endpoint
    cluster_ca_certificate = base64decode(aws_eks_cluster.this.certificate_authority[0].data)
    cluster_name           = aws_eks_cluster.this.name
  }
  depends_on = [aws_eks_access_policy_association.admin]
}

output "cluster_autoscaler_role_arn" {
  description = "IAM role of the Cluster Autoscaler (service account kube-system/cluster-autoscaler); null unless cluster_autoscaler = true."
  value       = local.autoscaler ? aws_iam_role.cluster_autoscaler[0].arn : null
}
