import "server-only";
import { SEMRESATTRS_PROJECT_NAME } from "@arizeai/openinference-semantic-conventions";
import { resourceFromAttributes } from "@opentelemetry/resources";
import { BatchSpanProcessor } from "@opentelemetry/sdk-trace-base";
import { NodeTracerProvider } from "@opentelemetry/sdk-trace-node";
import { ATTR_SERVICE_NAME } from "@opentelemetry/semantic-conventions";
import { env } from "@server/config/env";
import { PhoenixAgentExporter } from "./phoenix-exporter";

export function registerTelemetry() {
    const {
        PHOENIX_COLLECTOR_ENDPOINT,
        PHOENIX_PROJECT_NAME,
        PHOENIX_API_KEY,
    } = env();
    if (!PHOENIX_COLLECTOR_ENDPOINT) return;

    const provider = new NodeTracerProvider({
        resource: resourceFromAttributes({
            [ATTR_SERVICE_NAME]: "nextday-web",
            [SEMRESATTRS_PROJECT_NAME]: PHOENIX_PROJECT_NAME,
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
    console.info(
        `[telemetry] agent traces → ${PHOENIX_COLLECTOR_ENDPOINT} (project "${PHOENIX_PROJECT_NAME}")`,
    );
}
