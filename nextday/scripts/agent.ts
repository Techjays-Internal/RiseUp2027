import { mkdir, readFile, writeFile } from "node:fs/promises";
import { basename, dirname, join, resolve } from "node:path";
import { parseArgs } from "node:util";
import { RunTrace } from "@agents/shared/run-trace";
import { InMemoryProcurementPorts } from "@procurement/in-memory-ports";
import { executeProcurementRun } from "@procurement/run";
import { parsePurchaseList } from "@server/utils/marketplace-parse";
import { EVENT_LABELS } from "@/components/procurement/run-state";

const ROOT = resolve(import.meta.dirname, "..");
const SAMPLE = join(ROOT, "sample_data", "marketplace");
const SELLERS = [
    ["seller_fresh_mart.csv", "Fresh Mart"],
    ["seller_city_wholesale.csv", "City Wholesale"],
    ["seller_daily_needs.csv", "Daily Needs Store"],
] as const;

const USAGE = `Usage: npm run agent -- procure [purchase_list.csv] [--out report.md]

Runs the procurement agent end to end: one buyer subagent per seller asks that seller's agent
for a quote in parallel, the cheapest mix is chosen and orders are placed. Sellers are the three
synthetic shops in sample_data/marketplace, held in memory (no database needed).
Needs OPENAI_BASE_URL / OPENAI_API_KEY / OPENAI_MODEL in .env.local.`;

const money = (n: number | null | undefined) =>
    n === null || n === undefined
        ? "-"
        : `Rs ${n.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;

async function procure(listPath: string, outPath?: string) {
    const output: string[] = [];
    const print = (line = "") => {
        output.push(line);
        console.log(line);
    };
    const started = Date.now();
    const elapsed = () =>
        `${((Date.now() - started) / 1000).toFixed(1).padStart(5)}s`;

    const ports = new InMemoryProcurementPorts((event) => {
        print(`[${elapsed()}] ${EVENT_LABELS[event.type](event.data)}`);
        if (event.type === "message") {
            const text = String(event.data.content ?? "").replace(/\s+/g, " ");
            print(
                `          ${text.length > 220 ? `${text.slice(0, 220)}…` : text}`,
            );
        }
    }).addUser("buyer", "Anbu's Tea Stall");
    for (const [file, name] of SELLERS)
        await ports.addSellerCsv(join(SAMPLE, file), name);

    const { lines, warnings } = parsePurchaseList(
        basename(listPath),
        await readFile(listPath, "utf8"),
    );
    const runId = `cli-${new Date().toISOString().replace(/[:.]/g, "-")}`;
    const tracePath = join(ROOT, "traces", "procurement", `${runId}.jsonl`);
    const trace = new RunTrace(runId);

    print(`# Procurement run ${runId}`);
    print(
        `Buyer: Anbu's Tea Stall · list: ${basename(listPath)} (${lines.length} items)`,
    );
    for (const w of warnings) print(`  warning: ${w}`);
    print("");

    const result = await executeProcurementRun(
        { runId, buyerId: "buyer", lines },
        ports,
        { trace, tracePath },
    );
    print("");
    if (!result.ok) {
        print(`Run failed: ${(result.error as Error).message}`);
        process.exitCode = 1;
    } else {
        const decision = result.state.decision;
        print("## Decision");
        print(decision?.rationale ?? "");
        print("");
        print("| Item | Buy from | Product | Qty | Unit price | Line total |");
        print("| --- | --- | --- | --- | --- | --- |");
        for (const l of decision?.lines ?? []) {
            print(
                `| ${l.item} | ${l.seller_name} | ${l.product} | ${l.quantity} ${l.unit ?? ""} | ${money(l.unit_price)} | ${money(l.line_total)} |`,
            );
        }
        for (const u of decision?.unfilled ?? [])
            print(
                `Unfilled: ${u.item} (${u.quantity_missing} missing): ${u.reason}`,
            );
        print("");
        print(
            `Total ${money(decision?.total)} · baseline ${money(decision?.baseline_total)} · saved ${money(decision?.savings)}`,
        );
        print(
            `Orders: ${ports.orders.map((o) => `${o.sellerName} ${money(o.total)}`).join(", ") || "none"}`,
        );
    }
    const t = trace.totals();
    print("");
    print("## Trace");
    print(
        `${t.modelCalls} model calls · ${t.toolCalls} tool calls · ${t.inputTokens} input / ${t.outputTokens} output tokens · model time ${(t.modelLatencyMs / 1000).toFixed(1)}s · wall ${elapsed().trim()}`,
    );
    print(`Per-step trace: ${tracePath.replace(`${ROOT}/`, "")}`);

    if (outPath) {
        await mkdir(dirname(resolve(outPath)), { recursive: true });
        await writeFile(resolve(outPath), `${output.join("\n")}\n`);
        console.log(`Saved report to ${outPath}`);
    }
}

async function main() {
    const { positionals, values } = parseArgs({
        allowPositionals: true,
        options: {
            out: { type: "string" },
            help: { type: "boolean", short: "h" },
        },
    });
    const [command, list] = positionals;
    if (values.help || command !== "procure") {
        console.log(USAGE);
        process.exitCode = command && command !== "procure" ? 1 : 0;
        return;
    }
    await procure(
        resolve(list ?? join(SAMPLE, "purchase_list_cafe.csv")),
        values.out,
    );
}

await main();
