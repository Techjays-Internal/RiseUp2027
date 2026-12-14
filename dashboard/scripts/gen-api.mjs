// Generate the typed API client inputs from the contract (core/api/openapi.yaml):
//   src/api/schema.gen.ts      TypeScript types (openapi-typescript)
//   src/api/examples.gen.json  response examples keyed by operationId and status (MSW mocks)
// Usage: npm run gen         (write)    npm run gen -- --check   (fail if out of date)
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import openapiTS, { astToString } from "openapi-typescript";
import { parse } from "yaml";

const here = dirname(fileURLToPath(import.meta.url));
export const SPEC_PATH = resolve(here, "../../core/api/openapi.yaml");
export const SCHEMA_OUT = resolve(here, "../src/api/schema.gen.ts");
export const EXAMPLES_OUT = resolve(here, "../src/api/examples.gen.json");

const HEADER =
  "// GENERATED from core/api/openapi.yaml by scripts/gen-api.mjs. Do not edit; run `npm run gen`.\n";

export async function generateSchema() {
  const ast = await openapiTS(new URL(`file://${SPEC_PATH}`), {
    defaultNonNullable: false,
    // Free-form objects (AgentReport.inputs, ScanReport.verify, Span.attributes) as unknown maps.
    emptyObjectsUnknown: true,
  });
  return HEADER + astToString(ast);
}

export function generateExamples() {
  const spec = parse(readFileSync(SPEC_PATH, "utf8"));
  const out = {};
  const resolveRef = (obj) => {
    if (obj && obj.$ref) {
      const parts = obj.$ref.replace(/^#\//, "").split("/");
      return parts.reduce((node, key) => node[key], spec);
    }
    return obj;
  };
  for (const [path, item] of Object.entries(spec.paths)) {
    for (const [method, op] of Object.entries(item)) {
      if (!op || !op.operationId) continue;
      const responses = {};
      for (const [status, rawResp] of Object.entries(op.responses ?? {})) {
        const resp = resolveRef(rawResp);
        const json = resp?.content?.["application/json"];
        if (json && "example" in json) responses[status] = json.example;
      }
      out[op.operationId] = { method: method.toUpperCase(), path, responses };
    }
  }
  return JSON.stringify(out, null, 2) + "\n";
}

async function main() {
  const check = process.argv.includes("--check");
  const files = [
    [SCHEMA_OUT, await generateSchema()],
    [EXAMPLES_OUT, generateExamples()],
  ];
  let stale = false;
  for (const [file, content] of files) {
    if (check) {
      let current = "";
      try {
        current = readFileSync(file, "utf8");
      } catch {
        /* missing counts as stale */
      }
      if (current !== content) {
        console.error(`out of date: ${file} (run npm run gen)`);
        stale = true;
      }
    } else {
      writeFileSync(file, content);
      console.log(`wrote ${file}`);
    }
  }
  if (stale) process.exit(1);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  await main();
}
