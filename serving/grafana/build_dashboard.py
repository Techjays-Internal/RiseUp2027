"""Builds serving/grafana/dashboards/bos-llm.json. Edit the panel list here, not the JSON."""
import json, pathlib

DS = {"type": "prometheus", "uid": "prometheus"}
PANELS = [
    # (title, unit, [(expr, legend)], width)
    ("End-to-end latency p50 / p95 (vLLM)", "s", [
        ('histogram_quantile(0.50, sum by (le, model_name) (rate(vllm:e2e_request_latency_seconds_bucket[5m])))', "p50 {{model_name}}"),
        ('histogram_quantile(0.95, sum by (le, model_name) (rate(vllm:e2e_request_latency_seconds_bucket[5m])))', "p95 {{model_name}}")], 12),
    ("Time to first token p95 (vLLM)", "s", [
        ('histogram_quantile(0.95, sum by (le, model_name) (rate(vllm:time_to_first_token_seconds_bucket[5m])))', "{{model_name}}")], 12),
    ("Gateway latency p95 by model (incl. Gemini)", "s", [
        ('histogram_quantile(0.95, sum by (le, model) (rate(litellm_request_total_latency_metric_bucket[5m])))', "{{model}}")], 12),
    ("Gateway requests per second by model", "reqps", [
        ('sum by (model) (rate(litellm_requests_metric_total[5m]))', "{{model}}")], 12),
    ("Tokens per second (vLLM)", "short", [
        ('sum(rate(vllm:prompt_tokens_total[1m]))', "prompt"),
        ('sum(rate(vllm:generation_tokens_total[1m]))', "generation")], 12),
    ("Requests running / waiting (vLLM)", "short", [
        ('sum(vllm:num_requests_running)', "running"),
        ('sum(vllm:num_requests_waiting)', "waiting")], 12),
    ("Gateway spend, last 24 h (USD)", "currencyUSD", [
        ('sum by (model) (increase(litellm_spend_metric_total[24h]))', "{{model}}")], 12),
    ("Gateway spend by key, last 24 h (USD)", "currencyUSD", [
        ('sum by (api_key_alias) (increase(litellm_spend_metric_total[24h]))', "{{api_key_alias}}")], 12),
    ("Gateway failed requests per second", "reqps", [
        ('sum by (model) (rate(litellm_llm_api_failed_requests_metric_total[5m]))', "{{model}}")], 12),
    ("KV cache usage (vLLM)", "percentunit", [
        ('max(vllm:gpu_cache_usage_perc or vllm:kv_cache_usage_perc)', "kv cache")], 24),
]

def panel(i, title, unit, targets, w, y, x):
    return {
        "id": i + 1, "type": "timeseries", "title": title, "datasource": DS,
        "gridPos": {"h": 8, "w": w, "x": x, "y": y},
        "fieldConfig": {"defaults": {"unit": unit}, "overrides": []},
        "options": {"legend": {"displayMode": "list", "placement": "bottom"}},
        "targets": [{"refId": chr(65 + j), "datasource": DS, "expr": e, "legendFormat": l}
                    for j, (e, l) in enumerate(targets)],
    }

panels, x, y = [], 0, 0
for i, (t, u, tg, w) in enumerate(PANELS):
    if x + w > 24:
        x, y = 0, y + 8
    panels.append(panel(i, t, u, tg, w, y, x))
    x += w

dash = {"uid": "bos-llm", "title": "BOS LLM serving: cost and latency", "schemaVersion": 39,
        "version": 1, "editable": False, "time": {"from": "now-3h", "to": "now"},
        "refresh": "30s", "tags": ["bos", "llm", "week2"], "panels": panels}
out = pathlib.Path(__file__).parent / "dashboards" / "bos-llm.json"
out.write_text(json.dumps(dash, indent=2) + "\n")
print(f"wrote {out} with {len(panels)} panels")
