import "server-only";
import type { SandboxResult } from "@server/integrations/sandbox/docker";
import type {
    Forecaster,
    RangeForecast,
} from "@server/services/forecast.service";
import type { AccuracyReport } from "@server/utils/forecast-accuracy";
import type { SalesFrame } from "@/lib/datasets";

export interface AnalystFile {
    id: string;
    name: string;
    frame: SalesFrame;
}

export interface AnalystPorts {
    forecast: Forecaster;
    runPython: (
        code: string,
        files: Record<string, string>,
    ) => Promise<SandboxResult>;
    saveChart: (png: Buffer) => Promise<string>;
    today: () => string;
    recordForecast: (file: AnalystFile, result: RangeForecast) => Promise<void>;
    accuracy: () => Promise<AccuracyReport>;
}

export const NO_FILES =
    "No sales file is attached to this chat. Ask the owner to attach one with the paperclip button in the message box.";

export class AnalystContext {
    readonly files: Map<string, AnalystFile>;
    readonly chartIds: string[] = [];
    readonly code: string[] = [];
    readonly forecasts: { file: string; model: string; items: string[] }[] = [];
    readonly evidence: string[] = [];
    readonly budgetLog: { tool: string; reason: string }[] = [];

    note<T>(result: T): T {
        this.evidence.push(JSON.stringify(result));
        return result;
    }

    constructor(
        files: AnalystFile[],
        readonly ports: AnalystPorts,
    ) {
        this.files = new Map(files.map((f) => [f.name, f]));
    }

    resolve(name?: string): AnalystFile {
        if (!this.files.size) throw new Error(NO_FILES);
        const all = [...this.files.values()];
        if (!name) {
            if (all.length === 1) return all[0];
            throw new Error(
                `Several files are attached; pass \`file\` as one of: ${[...this.files.keys()].join(", ")}`,
            );
        }
        const key = name.trim().toLowerCase();
        const exact = all.find((f) => f.name.toLowerCase() === key);
        if (exact) return exact;
        const partial = all.filter((f) => f.name.toLowerCase().includes(key));
        if (partial.length === 1) return partial[0];
        throw new Error(
            `No attached file called '${name}'. Attached: ${[...this.files.keys()].join(", ")}`,
        );
    }
}
