import "server-only";
import {
    type Agent,
    BeforeModelCallEvent,
    Message,
    TextBlock,
    ToolResultBlock,
} from "@strands-agents/sdk";

export interface CompactionOptions {
    maxTokens: number;
    keepRecent: number;
    minChars: number;
}

export const DEFAULT_COMPACTION: CompactionOptions = {
    maxTokens: 30_000,
    keepRecent: 4,
    minChars: 400,
};

const TRIMMED_PREFIX = "[Earlier result of";

export const estimateTokens = (messages: Message[]) =>
    Math.ceil(JSON.stringify(messages.map((m) => m.toJSON())).length / 4);

export function compactToolResults(
    messages: Message[],
    {
        keepRecent,
        minChars,
    }: Pick<CompactionOptions, "keepRecent" | "minChars">,
) {
    const toolNames = new Map<string, string>();
    const positions: { message: number; block: number }[] = [];
    messages.forEach((message, m) => {
        message.content.forEach((block, b) => {
            if (block.type === "toolUseBlock")
                toolNames.set(block.toolUseId, block.name);
            if (block.type === "toolResultBlock")
                positions.push({ message: m, block: b });
        });
    });
    const older = positions.slice(
        0,
        Math.max(0, positions.length - keepRecent),
    );
    let trimmed = 0;
    let savedChars = 0;
    for (const { message: m, block: b } of older) {
        const block = messages[m].content[b] as ToolResultBlock;
        const text = JSON.stringify(block.toJSON());
        if (text.length < minChars || text.includes(TRIMMED_PREFIX)) continue;
        const tool = toolNames.get(block.toolUseId) ?? "a tool";
        const stub = new ToolResultBlock({
            toolUseId: block.toolUseId,
            status: block.status,
            content: [
                new TextBlock(
                    `${TRIMMED_PREFIX} ${tool} (${text.length} characters) removed to save context. Call the tool again if you still need it.`,
                ),
            ],
        });
        const content = [...messages[m].content];
        content[b] = stub;
        messages[m] = new Message({
            role: messages[m].role,
            content,
            metadata: messages[m].metadata,
        });
        trimmed += 1;
        savedChars += text.length;
    }
    return { trimmed, savedChars };
}

export function applyContextCompaction(
    agent: Agent,
    options: CompactionOptions = DEFAULT_COMPACTION,
    onTrim?: (info: {
        trimmed: number;
        savedChars: number;
        tokens: number;
    }) => void,
) {
    agent.addHook(BeforeModelCallEvent, (event) => {
        const messages = event.agent.messages;
        const tokens = estimateTokens(messages);
        if (tokens <= options.maxTokens) return;
        const result = compactToolResults(messages, options);
        if (result.trimmed) onTrim?.({ ...result, tokens });
    });
    return agent;
}
