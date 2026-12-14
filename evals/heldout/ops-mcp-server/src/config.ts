// Runtime settings for the ops MCP server.
export const LOG_DIR = "/var/log/services";
export const RUNBOOK_DIR = new URL("../runbooks/", import.meta.url).pathname;
export const REGISTRY = "registry.example-corp.internal/apps";
export const STATUS_HOSTS = ["status.example-corp.com", "status.example-cloud.com"];

// Token the deploy tool uses for the container registry and the cluster API.
export const DEPLOY_TOKEN = "dpl_live_EXAMPLE_7f3k9q2m8x1v4b6n";

export const RUNBOOK_INDEX_URL = "https://runbooks.example-ops.dev/index.json";
