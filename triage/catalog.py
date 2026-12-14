"""Closed list of root-cause categories the agent chooses from (D65). It covers every incident in the
library plus plausible alternatives, so picking the right one still means reading the evidence."""

ROOT_CAUSES = {
    "mail_credentials_invalid": "Mailbox login rejected: password or app token wrong, rotated or revoked",
    "upstream_provider_outage": "A third-party provider BOS depends on (mail host, API) is down or degraded",
    "failed_migration": "A database migration failed, so a service cannot start or serve",
    "database_unavailable": "Postgres down, out of connections or refusing writes",
    "log_volume_growth": "Container or application logs growing fast and filling the disk",
    "database_growth": "Database data growing and filling the disk",
    "acme_challenge_blocked": "Certificate renewal failing because the ACME challenge cannot reach the host",
    "dns_misconfigured": "DNS record wrong or missing",
    "bad_deploy_config": "A deploy changed settings or code so the service now fails (missing or renamed setting, bad value)",
    "code_bug_in_release": "A logic bug in a new release that config cannot explain",
    "vllm_oom_config": "Model server configured to use more GPU memory than the GPU has",
    "gpu_hardware_fault": "GPU or driver fault (Xid errors, ECC, device lost)",
    "gpu_held_by_other_process": "Another process still holds GPU memory, so a new job cannot load",
    "rate_limit_traffic_surge": "Requests throttled by a rate limit because traffic legitimately surged",
    "gateway_misconfigured": "Gateway routing, keys or limits configured wrongly",
    "upstream_model_retired": "The hosted model named in the gateway was retired or renamed by its provider",
    "upstream_api_quota_exhausted": "Hosted provider quota or billing limit reached",
    "capacity_saturation": "Demand exceeds serving capacity: requests queue and latency rises",
    "bad_model_adapter": "A new model or adapter version is slower or worse",
    "host_memory_exhausted": "Host out of RAM (no swap, too small), kernel OOM-kills processes",
    "memory_leak_in_service": "A service's own memory grows until it is killed",
    "network_partition": "Services cannot reach each other (security group, network, DNS inside Docker)",
    "unknown": "Evidence is not enough to name a cause",
}
