import "server-only";
import type { Agent, AgentResult } from "@strands-agents/sdk";

export function replyText(result: AgentResult) {
    return result.lastMessage.content
        .flatMap((block) => (block.type === "textBlock" ? [block.text] : []))
        .join("\n")
        .trim();
}

export function toolsUsedSince(agent: Agent, from: number) {
    const names = agent.messages
        .slice(from)
        .flatMap((m) =>
            m.content.flatMap((block) =>
                block.type === "toolUseBlock" ? [block.name] : [],
            ),
        );
    return [...new Set(names)];
}
