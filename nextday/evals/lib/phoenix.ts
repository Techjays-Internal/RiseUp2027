import { env } from "@server/config/env";
import { HttpStatusError, withRetry } from "@server/utils/retry";

async function api<T>(
    method: string,
    path: string,
    body?: unknown,
): Promise<T> {
    const { PHOENIX_COLLECTOR_ENDPOINT, PHOENIX_API_KEY } = env();
    const send = () =>
        fetch(`${PHOENIX_COLLECTOR_ENDPOINT?.replace(/\/$/, "")}${path}`, {
            method,
            headers: {
                "content-type": "application/json",
                ...(PHOENIX_API_KEY
                    ? { authorization: `Bearer ${PHOENIX_API_KEY}` }
                    : {}),
            },
            body: body === undefined ? undefined : JSON.stringify(body),
        });
    const attempt = async () => {
        const res = await send();
        if (!res.ok)
            throw new HttpStatusError(
                res.status,
                `Phoenix ${method} ${path} → ${res.status}: ${(await res.text()).slice(0, 300)}`,
            );
        return (await res.json()) as T;
    };
    return method === "GET" ? withRetry(attempt) : attempt();
}

export const phoenixEnabled = () => Boolean(env().PHOENIX_COLLECTOR_ENDPOINT);

export interface DatasetExample {
    id: string;
    input: Record<string, unknown>;
    output: Record<string, unknown>;
    metadata?: Record<string, unknown>;
}

export async function syncDataset(
    name: string,
    description: string,
    examples: DatasetExample[],
) {
    const existing = await api<{ data: { id: string }[] }>(
        "GET",
        `/v1/datasets?name=${encodeURIComponent(name)}`,
    );
    const upload = await api<{
        data: { dataset_id: string; version_id: string };
    }>("POST", "/v1/datasets/upload?sync=true", {
        action: existing.data.length ? "update" : "create",
        name,
        description,
        inputs: examples.map((e) => e.input),
        outputs: examples.map((e) => e.output),
        metadata: examples.map((e) => e.metadata ?? {}),
        example_ids: examples.map((e) => e.id),
    });
    const { dataset_id, version_id } = upload.data;
    const listed = await api<{
        data: { examples: { id: string; node_id: string }[] };
    }>("GET", `/v1/datasets/${dataset_id}/examples?version_id=${version_id}`);
    const exampleIds = new Map(
        listed.data.examples.map((e) => [e.id, e.node_id]),
    );
    return { datasetId: dataset_id, versionId: version_id, exampleIds };
}

export async function createExperiment(
    datasetId: string,
    versionId: string,
    name: string,
    metadata: Record<string, unknown>,
) {
    const { data } = await api<{
        data: { id: string; project_name: string | null };
    }>("POST", `/v1/datasets/${datasetId}/experiments`, {
        name,
        version_id: versionId,
        metadata,
        repetitions: 1,
    });
    return data;
}

export async function recordRun(
    experimentId: string,
    run: {
        exampleId: string;
        output: unknown;
        start: Date;
        end: Date;
        traceId?: string;
        error?: string;
    },
) {
    const { data } = await api<{ data: { id: string } }>(
        "POST",
        `/v1/experiments/${experimentId}/runs`,
        {
            dataset_example_id: run.exampleId,
            output: run.output,
            repetition_number: 1,
            start_time: run.start.toISOString(),
            end_time: run.end.toISOString(),
            trace_id: run.traceId ?? null,
            error: run.error ?? null,
        },
    );
    return data.id;
}

export async function recordEvaluation(
    runId: string,
    evaluation: {
        name: string;
        kind: "CODE" | "LLM";
        score: number;
        label: string;
        explanation: string;
        at: Date;
    },
) {
    await api("POST", "/v1/experiment_evaluations", {
        experiment_run_id: runId,
        name: evaluation.name,
        annotator_kind: evaluation.kind,
        start_time: evaluation.at.toISOString(),
        end_time: new Date().toISOString(),
        result: {
            score: evaluation.score,
            label: evaluation.label,
            explanation: evaluation.explanation,
        },
    });
}
