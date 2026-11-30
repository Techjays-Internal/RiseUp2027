// Spike: the loop of src/raw-loop.ts as a LangGraph graph, with a pause for a human before a tool runs.
// npx tsx scripts/spike-langgraph.ts   (fake model: this compares plumbing, not the model)
import { Annotation, Command, END, interrupt, MemorySaver, START, StateGraph } from "@langchain/langgraph";

const State = Annotation.Root({
  log: Annotation<string[]>({ reducer: (a, b) => a.concat(b), default: () => [] }),
  steps: Annotation<number>({ reducer: (a, b) => a + b, default: () => 0 }),
});

const graph = new StateGraph(State)
  .addNode("model", (s) => ({ steps: 1, log: [s.steps === 0 ? "model: use read_page" : "model: done"] }))
  .addNode("approve", () => ({ log: [`human: ${interrupt("Run read_page?")}`] }))
  .addNode("tool", () => ({ log: ["tool: page text"] }))
  .addEdge(START, "model")
  .addConditionalEdges("model", (s) => (s.log.at(-1) === "model: done" || s.steps >= 5 ? END : "approve"))
  .addEdge("approve", "tool")
  .addEdge("tool", "model")
  .compile({ checkpointer: new MemorySaver() });

const thread = { configurable: { thread_id: "spike" } };
await graph.invoke({}, thread);
console.log("paused at:", (await graph.getState(thread)).next);
const end = await graph.invoke(new Command({ resume: "yes" }), thread);
console.log(end.log);
console.log(graph.getGraph().drawMermaid());
