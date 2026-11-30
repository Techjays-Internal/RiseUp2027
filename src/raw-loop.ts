// The agent loop with no framework: model call, tool call, tool result, repeat until done.
export type Block =
  | { type: "text"; text: string }
  | { type: "tool_use"; id: string; name: string; input: Record<string, unknown> }
  | { type: "tool_result"; tool_use_id: string; content: string; is_error?: boolean }
  | { type: string; [key: string]: unknown };
export type Message = { role: "user" | "assistant"; content: string | Block[] };
export type Reply = { content: Block[]; stop_reason: string };
export type Tools = Record<string, (input: Record<string, unknown>) => Promise<string>>;

export async function runLoop(
  task: string,
  callModel: (messages: Message[]) => Promise<Reply>,
  tools: Tools,
  maxSteps: number,
): Promise<{ answer: string; steps: number; stopped: "done" | "max_steps" | "cut_off" }> {
  const messages: Message[] = [{ role: "user", content: task }];
  for (let step = 1; step <= maxSteps; step++) {
    const reply = await callModel(messages);
    messages.push({ role: "assistant", content: reply.content });
    if (reply.stop_reason !== "tool_use") {
      const answer = reply.content.map((b) => (b.type === "text" ? b.text : "")).join("");
      return { answer, steps: step, stopped: reply.stop_reason === "end_turn" ? "done" : "cut_off" };
    }
    const results: Block[] = [];
    for (const block of reply.content) {
      if (block.type !== "tool_use") continue;
      const { id, name, input } = block as Extract<Block, { type: "tool_use" }>;
      try {
        if (!Object.hasOwn(tools, name)) throw new Error(`Unknown tool: ${name}`);
        results.push({ type: "tool_result", tool_use_id: id, content: await tools[name]!(input) });
      } catch (err) {
        // hand the error back so the model can try something else
        results.push({ type: "tool_result", tool_use_id: id, content: String(err), is_error: true });
      }
    }
    messages.push({ role: "user", content: results });
  }
  return { answer: "", steps: maxSteps, stopped: "max_steps" };
}
