# Default StorageClass for real EKS clusters: encrypted gp3 EBS volumes through the EBS CSI driver
# (module eks-cluster ebs_csi_driver). The emulator uses eks-local-storage instead.
resource "kubectl_manifest" "gp3" {
  yaml_body = yamlencode({
    apiVersion = "storage.k8s.io/v1"
    kind       = "StorageClass"
    metadata = {
      name        = "gp3"
      annotations = { "storageclass.kubernetes.io/is-default-class" = "true" }
    }
    provisioner          = "ebs.csi.aws.com"
    volumeBindingMode    = "WaitForFirstConsumer"
    reclaimPolicy        = "Delete"
    allowVolumeExpansion = true
    parameters           = { type = "gp3", encrypted = "true" }
  })
}
