// The agent loop written by hand, with no framework: call the model, run the tool it asks for,
// send the result back, repeat until it answers or we hit MAX_STEPS.
// Kept on purpose (playbook, week 1 Tuesday) to show what Mastra does for us. See DECISIONS.md.
//
//   npm run audit:raw -- [--data evals/fixtures/base.json] [--page <slug>]
import "dotenv/config";
import { loadSnapshot, findPage } from "./data.ts";
import { checkPage } from "./rules/engine.ts";

const MAX_STEPS = 8;
const arg = (n: string) => {
  const i = process.argv.indexOf(`--${n}`);
  return i > -1 ? process.argv[i + 1] : undefined;
};
const key = process.env.GOOGLE_API_KEY;
if (!key) throw new Error("GOOGLE_API_KEY is not set");
const model = (process.env.AUDITOR_MODEL ?? "google/gemini-2.5-flash").replace(/^google\//, "");
const snap = loadSnapshot(arg("data") ?? "evals/fixtures/base.json");
const slug = arg("page") ?? snap.pages[0].slug;

// 1. Tool schemas, hand-written in Gemini's own format (Mastra derives these from zod for us).
const tools = [{
  functionDeclarations: [
    { name: "get_page", description: "Read one portfolio page", parameters: { type: "OBJECT", properties: { slug: { type: "STRING" } }, required: ["slug"] } },
    { name: "check_rules", description: "Run publishing rules on one page", parameters: { type: "OBJECT", properties: { slug: { type: "STRING" } }, required: ["slug"] } },
  ],
}];

// 2. Tool dispatch, by hand.
function runTool(name: string, args: any): unknown {
  const page = findPage(snap, args?.slug);
  if (!page) return { error: `unknown slug ${args?.slug}` };
  if (name === "get_page") return { slug: page.slug, tags: page.tags, filmedAt: page.filmedAt, mediaCount: page.blocks?.flatMap((b) => b.media ?? []).length };
  if (name === "check_rules") return { findings: checkPage(snap, page).map((f) => `${f.severity} ${f.ruleId} ${f.target}: ${f.message}`) };
  return { error: `unknown tool ${name}` };
}

// 3. Conversation state, by hand.
const contents: any[] = [{ role: "user", parts: [{ text: `Audit the portfolio page "${slug}" with your tools, then summarise its problems in 3 bullets.` }] }];

for (let step = 1; step <= MAX_STEPS; step++) {
  const t0 = performance.now();
  // 4. Retries, by hand (only for rate limits / server errors).
  let res: Response | undefined;
  for (let attempt = 0; attempt < 3; attempt++) {
    res = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-goog-api-key": key },
      body: JSON.stringify({ contents, tools }),
    });
    if (res.status !== 429 && res.status < 500) break;
    await new Promise((r) => setTimeout(r, 2000 * 2 ** attempt));
  }
  const data: any = await res!.json();
  if (!res!.ok) throw new Error(`Gemini ${res!.status}: ${data?.error?.message}`);
  const msg = data.candidates[0].content;
  const u = data.usageMetadata ?? {};
  contents.push(msg);

  const calls = (msg.parts ?? []).filter((p: any) => p.functionCall);
  console.log(`● step ${step}  ${Math.round(performance.now() - t0)}ms  tokens in=${u.promptTokenCount} out=${u.candidatesTokenCount}  → ${calls.map((c: any) => c.functionCall.name).join(", ") || "answer"}`);
  if (!calls.length) {
    console.log("\n" + (msg.parts ?? []).map((p: any) => p.text ?? "").join("").trim());
    process.exit(0);
  }
  // 5. Run each requested tool and append its result to the conversation.
  contents.push({
    role: "user",
    parts: calls.map((c: any) => {
      const out = runTool(c.functionCall.name, c.functionCall.args);
      console.log(`    ↳ ${c.functionCall.name}(${JSON.stringify(c.functionCall.args)}) → ${JSON.stringify(out).slice(0, 100)}`);
      return { functionResponse: { name: c.functionCall.name, response: { result: out } } };
    }),
  });
}
console.log(`Stopped: hit MAX_STEPS=${MAX_STEPS} without a final answer.`);
process.exitCode = 1;
