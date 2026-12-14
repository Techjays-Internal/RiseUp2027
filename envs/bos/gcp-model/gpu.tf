# GPU fine-tuning and GPU serving on Cloud Run (NVIDIA L4), next to the CPU service in main.tf.
#
#   make gcp-gpu-finetune   upload data + script, run the training job (about 15 minutes)
#   make gcp-gpu-serve      serve the merged model with vLLM on a GPU (TF_VAR_gpu_model set)
#   make gcp-gpu-compare    the GPU model and Gemini on the same held-out headlines, in parallel
#
# The training identity may write the bucket; the serving identity (main.tf) may only read it.

module "sa_train" {
  source       = "../../../modules/service-account"
  project_id   = var.project_id
  account_id   = "${local.name}-train"
  display_name = "BOS model fine-tuning job (reads data, writes the model to the bucket)"
  depends_on   = [google_project_service.apis]
}

resource "google_storage_bucket_iam_member" "train_writes" {
  bucket = module.models_bucket.name
  role   = "roles/storage.objectUser"
  member = module.sa_train.member
}

resource "google_cloud_run_v2_job" "finetune_gpu" {
  project             = var.project_id
  name                = "${local.name}-finetune-gpu"
  location            = var.region
  deletion_protection = false
  labels              = local.labels

  template {
    task_count = 1
    template {
      service_account               = module.sa_train.email
      timeout                       = "3600s"
      max_retries                   = 0 # a failed run costs GPU time: look, then rerun by hand
      execution_environment         = "EXECUTION_ENVIRONMENT_GEN2"
      gpu_zonal_redundancy_disabled = true # the quota this project has
      node_selector {
        accelerator = "nvidia-l4"
      }

      volumes {
        name = "work"
        gcs {
          bucket    = module.models_bucket.name
          read_only = false
        }
      }

      containers {
        # PyTorch with CUDA 13.0 (the L4 driver here reports CUDA 13.0), pinned tag.
        image   = "docker.io/pytorch/pytorch:2.14.1-cuda13.0-cudnn9-runtime"
        command = ["bash", "-c"]
        args = [join(" && ", [
          # The image's Python is marked externally managed (PEP 668); this container is throwaway.
          "pip install -q --no-cache-dir --break-system-packages transformers==5.27.1 peft==0.22.0 accelerate==1.16.0 pyyaml",
          "python /work/gpu/train_gpu.py",
        ])]
        env {
          name  = "WORK"
          value = "/work"
        }
        env {
          name  = "HF_HOME"
          value = "/tmp/hf" # the base model download stays on the instance, not in the bucket
        }
        resources {
          limits = { cpu = "8", memory = "32Gi", "nvidia.com/gpu" = "1" }
        }
        volume_mounts {
          name       = "work"
          mount_path = "/work"
        }
      }
    }
  }
  depends_on = [google_storage_bucket_iam_member.train_writes]
}

# Serving the GPU-trained model: vLLM (OpenAI-compatible API) on one L4.
resource "google_cloud_run_v2_service" "gpu" {
  count               = var.gpu_model == "" ? 0 : 1
  project             = var.project_id
  name                = "${local.name}-gpu"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = false
  labels              = local.labels

  template {
    service_account                  = module.sa.email # read-only on the bucket
    execution_environment            = "EXECUTION_ENVIRONMENT_GEN2"
    gpu_zonal_redundancy_disabled    = true
    max_instance_request_concurrency = 32
    timeout                          = "120s"
    node_selector {
      accelerator = "nvidia-l4"
    }
    scaling {
      min_instance_count = var.min_instances
      max_instance_count = 1
    }
    volumes {
      name = "models"
      gcs {
        bucket    = module.models_bucket.name
        read_only = true
      }
    }
    containers {
      image = "docker.io/vllm/vllm-openai:v0.35.0-x86_64"
      args = [
        "--model", "/models/models/${var.gpu_model}", "--served-model-name", var.gpu_model,
        "--host", "0.0.0.0", "--port", "8080", "--dtype", "bfloat16",
        "--max-model-len", "1024", "--gpu-memory-utilization", "0.85",
      ]
      ports {
        container_port = 8080
      }
      resources {
        limits = { cpu = "8", memory = "32Gi", "nvidia.com/gpu" = "1" }
      }
      volume_mounts {
        name       = "models"
        mount_path = "/models"
      }
      startup_probe {
        http_get {
          path = "/health"
          port = 8080
        }
        initial_delay_seconds = 30
        period_seconds        = 10
        failure_threshold     = 60 # a cold instance pulls a 10 GB image and loads 3 GB of weights
        timeout_seconds       = 5
      }
    }
  }
}

resource "google_cloud_run_v2_service_iam_member" "gpu_invokers" {
  for_each = var.gpu_model == "" ? toset([]) : toset(var.invokers)
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_service.gpu[0].name
  role     = "roles/run.invoker"
  member   = each.value
}

variable "gpu_model" {
  description = "Folder under models/ in the bucket to serve on the GPU, for example bos-finsent-ft-gpu-v1. Empty: no GPU service."
  type        = string
  default     = ""
}

output "gpu_url" {
  description = "GPU service URL (private: IAM invokers only)."
  value       = try(google_cloud_run_v2_service.gpu[0].uri, null)
}
