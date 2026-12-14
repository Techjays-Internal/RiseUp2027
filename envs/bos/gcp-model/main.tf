# The Week 2 model on GCP (Cloud Run), for show-and-tell: the same gateway and the same
# versioned model files as envs/bos/staging-model on AWS, without a server to keep running.
#
#   make gcp-model            plan -> review -> type yes -> apply   (scripts/gcp/tf.sh)
#   make gcp-model-release    upload models, build images, then apply the service
#   make gcp-model-demo       ask both models through the gateway (Gemini format)
#   make gcp-model-down       destroy behind the same approval
#
# Project riseup-devops-sandbox only (its $20/month budget cuts billing off at 100%).

locals {
  name     = "bos-model"
  manifest = jsondecode(file("${path.module}/../../../llmops/results/model-manifest.json"))
  labels   = { project = "bos", env = "gcp-model", program = "rise-up-2027", repo = "riseup-infra" }
  apis     = ["run.googleapis.com", "artifactregistry.googleapis.com", "cloudbuild.googleapis.com", "storage.googleapis.com", "iam.googleapis.com"]
}

resource "google_project_service" "apis" {
  for_each           = toset(local.apis)
  project            = var.project_id
  service            = each.value
  disable_on_destroy = false # other work in the project may use them
}

module "sa" {
  source       = "../../../modules/service-account"
  project_id   = var.project_id
  account_id   = "${local.name}-run"
  display_name = "BOS model gateway on Cloud Run (reads the model bucket only)"
  depends_on   = [google_project_service.apis]
}

module "models_bucket" {
  source        = "../../../modules/gcs-bucket"
  project_id    = var.project_id
  name          = "${var.project_id}-${local.name}"
  location      = var.region
  versioning    = false # files are named by content hash; a new model is a new name
  force_destroy = true  # `make gcp-model-down` removes the copies; the originals stay in AWS S3
  iam           = [{ role = "roles/storage.objectViewer", member = module.sa.member }]
  labels        = local.labels
  depends_on    = [google_project_service.apis]
}

module "registry" {
  source     = "../../../modules/artifact-registry"
  project_id = var.project_id
  region     = var.region
  name       = local.name
  keep_count = 5
  labels     = local.labels
  depends_on = [google_project_service.apis]
}

# The service needs images, which exist only after `make gcp-model-release` built them.
module "serving" {
  source                = "../../../modules/gcp-model-serving"
  count                 = var.gateway_image == "" ? 0 : 1
  project_id            = var.project_id
  region                = var.region
  name                  = local.name
  service_account_email = module.sa.email
  gateway_image         = var.gateway_image
  llama_image           = var.llama_image
  model_bucket          = module.models_bucket.name
  models = {
    bos-finsent-ft   = { file = local.manifest.files.ft.file, alias = "ft", cpu = 4, memory = "6Gi" }
    bos-finsent-base = { file = local.manifest.files.base.file, alias = "base", cpu = 2, memory = "4Gi" }
  }
  gateway_key_hashes = var.gateway_key_hashes
  invokers           = var.invokers
  min_instances      = var.min_instances
  max_instances      = 2
  labels             = local.labels
}
