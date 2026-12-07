# Offline plan tests of the scaling inputs (mock provider: no cluster needed).
mock_provider "kubectl" {}

variables {
  name     = "web"
  image    = "nginx:1.27"
  port     = 80
  replicas = 2
}

run "defaults_fixed_replicas" {
  command = plan
  assert {
    condition     = yamldecode(kubectl_manifest.workload.yaml_body).spec.replicas == 2
    error_message = "replicas must stay in the Deployment by default"
  }
  assert {
    condition     = length(kubectl_manifest.hpa) == 0 && length(kubectl_manifest.pdb) == 0
    error_message = "no HPA or PDB by default"
  }
  assert {
    condition     = !can(yamldecode(kubectl_manifest.workload.yaml_body).spec.template.spec.topologySpreadConstraints)
    error_message = "no topology spread by default"
  }
}

run "hpa_pdb_spread" {
  command = plan
  variables {
    hpa_max_replicas    = 6
    hpa_memory_target   = 80
    pdb_min_available   = 1
    spread_across_zones = true
  }
  assert {
    condition     = !can(yamldecode(kubectl_manifest.workload.yaml_body).spec.replicas)
    error_message = "with an HPA the Deployment must not pin replicas"
  }
  assert {
    condition     = yamldecode(kubectl_manifest.hpa[0].yaml_body).spec.minReplicas == 2 && yamldecode(kubectl_manifest.hpa[0].yaml_body).spec.maxReplicas == 6 && length(yamldecode(kubectl_manifest.hpa[0].yaml_body).spec.metrics) == 2
    error_message = "HPA min/max/metrics wrong"
  }
  assert {
    condition     = yamldecode(kubectl_manifest.pdb[0].yaml_body).spec.minAvailable == 1
    error_message = "PDB missing"
  }
  assert {
    condition     = yamldecode(kubectl_manifest.workload.yaml_body).spec.template.spec.topologySpreadConstraints[0].topologyKey == "topology.kubernetes.io/zone"
    error_message = "zone spread missing"
  }
}

run "stateful_ignores_hpa" {
  command = plan
  variables {
    stateful         = true
    hpa_max_replicas = 4
  }
  assert {
    condition     = length(kubectl_manifest.hpa) == 0 && yamldecode(kubectl_manifest.workload.yaml_body).spec.replicas == 1
    error_message = "StatefulSets keep one replica and get no HPA"
  }
}
