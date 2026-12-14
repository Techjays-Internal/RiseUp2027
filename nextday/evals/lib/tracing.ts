import { SEMRESATTRS_PROJECT_NAME } from "@arizeai/openinference-semantic-conventions";
import { trace } from "@opentelemetry/api";
import { resourceFromAttributes } from "@opentelemetry/resources";
import { BatchSpanProcessor } from "@opentelemetry/sdk-trace-base";
import { NodeTracerProvider } from "@opentelemetry/sdk-trace-node";
import { ATTR_SERVICE_NAME } from "@opentelemetry/semantic-conventions";
import { env } from "@server/config/env";
import {
    EVAL_TRACER,
    PhoenixAgentExporter,
} from "@server/telemetry/phoenix-exporter";

export function registerEvalTracing(projectName: string | null) {
    const { PHOENIX_COLLECTOR_ENDPOINT, PHOENIX_API_KEY } = env();
    let provider: NodeTracerProvider | undefined;
    if (PHOENIX_COLLECTOR_ENDPOINT && projectName) {
        provider = new NodeTracerProvider({
            resource: resourceFromAttributes({
                [ATTR_SERVICE_NAME]: "nextday-evals",
                [SEMRESATTRS_PROJECT_NAME]: projectName,
            }),
            spanProcessors: [
                new BatchSpanProcessor(
                    new PhoenixAgentExporter({
                        url: `${PHOENIX_COLLECTOR_ENDPOINT.replace(/\/$/, "")}/v1/traces`,
                        headers: PHOENIX_API_KEY
                            ? { authorization: `Bearer ${PHOENIX_API_KEY}` }
                            : undefined,
                    }),
                ),
            ],
        });
        provider.register();
    }
    return {
        tracer: trace.getTracer(EVAL_TRACER),
        shutdown: async () => {
            await provider?.forceFlush();
            await provider?.shutdown();
        },
    };
}
