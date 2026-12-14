# Platform: Google Cloud Run

## Use this when (evidence)
- The app already runs on Google Cloud (`app.yaml`, `cloudbuild.yaml`, a Cloud Run
  `service.yaml`, `gcloud run deploy` in CI), or the engineer chooses GCP, and its services are
  stateless HTTP containers.
- Not when the app needs a TCP datastore in a container (Redis or Postgres images):
  `internal/target` moves such apps to `gcp:kubernetes`, because Cloud Run cannot host them.
  Managed Cloud SQL is fine.

## Modules
| Need | Module |
|---|---|
| Each service | `cloudrun-service` (`image`, `port`, `cpu`, `memory`, `min_instances`, `max_instances`, `secrets`, `health_path`, `ingress`, `allow_unauthenticated`, `kms_key_name`, `deletion_protection`) |
| Network for private services and datastores | `vpc-network` |
| Database | `cloudsql-database` |
| Secrets | `secretmanager-secrets` (ids `<app>-<env>-<name>`) |
| Images | `artifactregistry-repository` (images built by infra-pilot) |
| Buckets, topics, CDN | `gcs-bucket`, `pubsub-topic`, `cloudcdn-backend` |

Policies: Cloud Run accepts traffic from everywhere only for services the spec marks public
(IP-012); buckets enforce public access prevention (IP-013); no `allUsers` grants except the Cloud
Run invoker of a public service (IP-014).

## dev vs staging
| Setting | dev | staging |
|---|---|---|
| `min_instances` | 0 (scale to zero) | at least 1 per public service (no cold start); `max_instances` set |
| `deletion_protection` | off | on |
| Cloud SQL | zonal, small | regional (HA), backups, deletion protection |
| Ingress | public only where the spec says | same; internal services `INGRESS_TRAFFIC_INTERNAL_ONLY` |

The ENV gate rules check AWS resources; on GCP the profile is applied in the spec and must be
checked in the review by hand. Say so in the review.

## Health check
`https://<service URL><health_path>` returns 200 (from the `endpoints` output). Private services
are checked from inside the VPC or through the public service.

## Teardown caveats
Services with `deletion_protection = true` need an approved change first. Artifact Registry
images and the state bucket remain. On the local floci-gcp emulator, VMs and functions are
control plane only, so their health checks are skipped (`internal/health`).
