import { readFileSync } from "node:fs";
import { join } from "node:path";
import { parse } from "yaml";
import { z } from "zod";

const front = z.object({
  name: z.string(),
  title: z.string(),
  viewport: z.object({ width: z.number(), height: z.number() }),
});

export function loadPersona(dir: string, name: string) {
  if (!/^[a-z-]+$/.test(name)) throw new Error(`Bad persona name: ${name}`);
  const match = readFileSync(join(dir, `${name}.md`), "utf8").match(/^---\n([\s\S]*?)\n---\n([\s\S]*)$/);
  if (!match) throw new Error(`Persona ${name} has no front matter`);
  return { ...front.parse(parse(match[1]!)), prompt: match[2]!.trim() };
}
