# End-to-end: create the EKS cluster (real k3s on the emulator), then roll out an nginx workload
# through the Kubernetes API. eks-workload waits for the rollout, so a pass means pods are running.
run "cluster_and_workload" {
  command = apply

  assert {
    condition     = output.cluster_name == "agc-eks"
    error_message = "cluster name is wrong"
  }
  assert {
    condition     = startswith(output.cluster_endpoint, "https://")
    error_message = "cluster endpoint must be HTTPS"
  }
  assert {
    condition     = output.web_endpoint == "web.default.svc.cluster.local:8080"
    error_message = "workload service endpoint is wrong"
  }
}
