import { readFileSync } from "node:fs";
import { parse } from "yaml";
import { z } from "zod";

const schema = z.strictObject({
  model: z.string().regex(/^(claude-code|anthropic|openai|google-genai):\S+$/, 'model must be "provider:model"'),
  app: z.strictObject({ url: z.url(), repo: z.string(), start: z.string() }),
  personas: z.array(z.string()).min(1),
  budgets: z.strictObject({
    max_steps_per_persona: z.number().int().positive(),
    max_usd_per_run: z.number().positive(),
    max_wall_min: z.number().positive(),
    prove_runs: z.number().int().positive(),
  }),
  paths: z.strictObject({ runs: z.string(), repro_tests: z.string(), personas: z.string(), skills: z.string() }),
});

export type Config = z.infer<typeof schema>;
export const parseConfig = (text: string): Config => schema.parse(parse(text));
export const loadConfig = (path = "bughunter.config.yaml"): Config => parseConfig(readFileSync(path, "utf8"));
