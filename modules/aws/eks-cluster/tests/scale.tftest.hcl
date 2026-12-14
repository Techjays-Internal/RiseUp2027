# Offline plan tests of the scaling inputs (mock providers: no emulator or credentials needed).
mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}

variables {
  name        = "shop"
  subnet_ids  = ["subnet-a", "subnet-b"]
  kms_key_arn = "arn:aws:kms:us-east-1:000000000000:key/00000000-0000-0000-0000-000000000000"
}

run "defaults_no_autoscaler_resources" {
  command = plan
  assert {
    condition     = length(aws_iam_role.cluster_autoscaler) == 0 && length(aws_eks_pod_identity_association.cluster_autoscaler) == 0 && length(aws_eks_addon.metrics_server) == 0
    error_message = "no autoscaler or metrics-server resources by default"
  }
  assert {
    condition     = aws_eks_node_group.this[0].scaling_config[0].min_size == 1 && aws_eks_node_group.this[0].scaling_config[0].max_size == 3
    error_message = "node group size defaults changed"
  }
}

run "autoscaler_ready" {
  command = plan
  variables {
    cluster_autoscaler = true
    metrics_server     = true
    ebs_csi_driver     = false
    node_min_size      = 2
    node_desired_size  = 2
    node_max_size      = 6
  }
  assert {
    condition     = length(aws_iam_role.cluster_autoscaler) == 1 && aws_eks_pod_identity_association.cluster_autoscaler[0].service_account == "cluster-autoscaler"
    error_message = "autoscaler role and pod identity association expected"
  }
  assert {
    condition     = length(aws_eks_addon.pod_identity_agent) == 1 && length(aws_eks_addon.metrics_server) == 1
    error_message = "the pod identity agent and metrics-server add-ons are needed"
  }
}
