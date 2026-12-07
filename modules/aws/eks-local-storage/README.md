# eks-local-storage

Installs the k3s **local-path** provisioner (`rancher/local-path-provisioner:v0.0.30`) as the default
StorageClass on an **emulated** EKS cluster. Floci starts its k3s without a storage provisioner, so
StatefulSet volume claims (Postgres, Redis) would stay `Pending`.

infra-pilot adds it automatically (generated `cluster-addons.tf`) for Kubernetes deployments on the
emulator. Real EKS clusters should use the EBS CSI driver add-on instead.

The provisioner runs as an unprivileged user (UID 65534) with a read-only root filesystem, no Linux
capabilities, no privilege escalation and the `RuntimeDefault` seccomp profile: it only calls the
Kubernetes API. Volume directories are created by its short-lived helper pods.
