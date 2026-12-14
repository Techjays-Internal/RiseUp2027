import {
    type BaseModelConfig,
    type Message,
    Model,
    type ModelStreamEvent,
} from "@strands-agents/sdk";

export type ScriptedTurn =
    | { text: string; inputTokens?: number; outputTokens?: number }
    | {
          tool: string;
          input: Record<string, unknown>;
          inputTokens?: number;
          outputTokens?: number;
      }
    | { error: Error };

export class ScriptedModel extends Model<BaseModelConfig> {
    readonly seen: Message[][] = [];
    private config: BaseModelConfig = { modelId: "scripted" };
    private index = 0;

    constructor(private readonly turns: ScriptedTurn[]) {
        super();
    }

    updateConfig(config: BaseModelConfig) {
        this.config = { ...this.config, ...config };
    }

    getConfig() {
        return this.config;
    }

    get calls() {
        return this.index;
    }

    async *stream(messages: Message[]): AsyncIterable<ModelStreamEvent> {
        this.seen.push(messages.map((m) => m));
        const turn = this.turns[Math.min(this.index, this.turns.length - 1)];
        this.index += 1;
        if ("error" in turn) throw turn.error;
        yield {
            type: "modelMessageStartEvent",
            role: "assistant",
        } as ModelStreamEvent;
        if ("tool" in turn) {
            yield {
                type: "modelContentBlockStartEvent",
                start: {
                    type: "toolUseStart",
                    name: turn.tool,
                    toolUseId: `call-${this.index}`,
                },
            } as ModelStreamEvent;
            yield {
                type: "modelContentBlockDeltaEvent",
                delta: {
                    type: "toolUseInputDelta",
                    input: JSON.stringify(turn.input),
                },
            } as ModelStreamEvent;
        } else {
            yield { type: "modelContentBlockStartEvent" } as ModelStreamEvent;
            yield {
                type: "modelContentBlockDeltaEvent",
                delta: { type: "textDelta", text: turn.text },
            } as ModelStreamEvent;
        }
        yield { type: "modelContentBlockStopEvent" } as ModelStreamEvent;
        yield {
            type: "modelMessageStopEvent",
            stopReason: "tool" in turn ? "toolUse" : "endTurn",
        } as ModelStreamEvent;
        const inputTokens = turn.inputTokens ?? 100;
        const outputTokens = turn.outputTokens ?? 10;
        yield {
            type: "modelMetadataEvent",
            usage: {
                inputTokens,
                outputTokens,
                totalTokens: inputTokens + outputTokens,
            },
        } as ModelStreamEvent;
    }
}
