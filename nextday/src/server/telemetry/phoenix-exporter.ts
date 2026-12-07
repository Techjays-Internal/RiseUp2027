import "server-only";
import { convertGenAISpanAttributesToOpenInferenceSpanAttributes } from "@arizeai/openinference-genai";
import { OTLPTraceExporter } from "@opentelemetry/exporter-trace-otlp-proto";
import type { ReadableSpan } from "@opentelemetry/sdk-trace-base";

type ResultCallback = Parameters<OTLPTraceExporter["export"]>[1];

const AGENT_TRACER = process.env.OTEL_SERVICE_NAME || "strands-agents";

export const EVAL_TRACER = "nextday-evals";
const EXPORTED_SCOPES = new Set([AGENT_TRACER, EVAL_TRACER]);

export class PhoenixAgentExporter extends OTLPTraceExporter {
    override export(spans: ReadableSpan[], resultCallback: ResultCallback) {
        const agentSpans = spans
            .filter((span) =>
                EXPORTED_SCOPES.has(span.instrumentationScope.name),
            )
            .map((span) => {
                (
                    span as { attributes: ReadableSpan["attributes"] }
                ).attributes = {
                    ...span.attributes,
                    ...convertGenAISpanAttributesToOpenInferenceSpanAttributes(
                        span.attributes,
                    ),
                    ...(span.name.startsWith("execute_agent_loop_cycle")
                        ? { "openinference.span.kind": "CHAIN" }
                        : {}),
                };
                return span;
            });
        if (agentSpans.length === 0) return resultCallback({ code: 0 });
        super.export(agentSpans, (result) => {
            if (result.code !== 0) {
                console.warn(
                    `[telemetry] Phoenix rejected ${agentSpans.length} span(s): ${result.error?.message ?? "unknown error"}` +
                        " (check PHOENIX_API_KEY and that Phoenix is running; restart the server after changing .env.local)",
                );
            }
            resultCallback(result);
        });
    }
}
