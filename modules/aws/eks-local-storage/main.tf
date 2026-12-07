# k3s local-path storage provisioner as the default StorageClass, for emulated EKS clusters
# (Floci starts k3s without one, so volume claims of StatefulSets would stay Pending).
# Not for real EKS: use the EBS CSI driver add-on there.
data "kubectl_file_documents" "this" {
  content = file("${path.module}/local-path-storage.yaml")
}

resource "kubectl_manifest" "this" {
  for_each  = data.kubectl_file_documents.this.manifests
  yaml_body = each.value
}
