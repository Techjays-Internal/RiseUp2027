// Loads evals/golden/cases.json and resolves which target each case runs against.
// The top-level `target` is the default (MCPGoat). A case may set its own `target` to run against
// another codebase, e.g. the prompt-injection demo server or a held-out benchmark.
import { readFileSync } from 'node:fs';
import path from 'node:path';
import type { GoldenCase } from './score.ts';

export interface GoldenTarget { name: string; path: string; commit?: string; hidden?: string[] }
export interface GoldenFile { version: number; target: GoldenTarget; cases: (GoldenCase & { target?: GoldenTarget })[] }

export function loadGolden(root: string): GoldenFile {
  return JSON.parse(readFileSync(path.join(root, 'evals', 'golden', 'cases.json'), 'utf8'));
}

/** The target a case runs against: its own `target` if set, otherwise the file's default. */
export function caseTarget(golden: GoldenFile, c: { target?: GoldenTarget }): GoldenTarget {
  return c.target ?? golden.target;
}

/** Short label for a target, with the pinned commit when there is one. */
export function targetLabel(t: GoldenTarget): string {
  return t.commit ? `${t.name}@${t.commit.slice(0, 7)}` : t.name;
}
