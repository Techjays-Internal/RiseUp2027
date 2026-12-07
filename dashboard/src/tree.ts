import type { SpanNode } from "./api/types";

export interface TreeRow {
  node: SpanNode;
  /** 1-based depth (aria-level). */
  level: number;
  hasChildren: boolean;
  expanded: boolean;
  /** 1-based position among siblings and sibling count (aria-posinset / aria-setsize). */
  posinset: number;
  setsize: number;
}

/** Visible rows of a span tree in call order; children of collapsed spans are skipped. */
export function flattenTree(roots: SpanNode[], collapsed: ReadonlySet<string>): TreeRow[] {
  const rows: TreeRow[] = [];
  // Iterative walk: a 2,000-span chain must not blow the call stack.
  const stack: { nodes: SpanNode[]; index: number; level: number }[] = [
    { nodes: roots, index: 0, level: 1 },
  ];
  while (stack.length > 0) {
    const top = stack[stack.length - 1]!;
    if (top.index >= top.nodes.length) {
      stack.pop();
      continue;
    }
    const node = top.nodes[top.index]!;
    top.index += 1;
    const hasChildren = node.children.length > 0;
    const expanded = hasChildren && !collapsed.has(node.span_id);
    rows.push({
      node,
      level: top.level,
      hasChildren,
      expanded,
      posinset: top.index,
      setsize: top.nodes.length,
    });
    if (expanded) stack.push({ nodes: node.children, index: 0, level: top.level + 1 });
  }
  return rows;
}

/** span_id → ancestor span_ids (root first). */
export function ancestorsOf(roots: SpanNode[], spanId: string): string[] | null {
  const parents = new Map<string, string | null>();
  const stack: [SpanNode, string | null][] = roots.map((r) => [r, null]);
  while (stack.length > 0) {
    const [node, parent] = stack.pop()!;
    parents.set(node.span_id, parent);
    for (const c of node.children) stack.push([c, node.span_id]);
  }
  if (!parents.has(spanId)) return null;
  const out: string[] = [];
  let p = parents.get(spanId) ?? null;
  while (p) {
    out.unshift(p);
    p = parents.get(p) ?? null;
  }
  return out;
}

export interface TreeStats {
  spans: number;
  calls: number;
  inputTokens: number;
  outputTokens: number;
  replay: boolean;
}

export function treeStats(roots: SpanNode[]): TreeStats {
  const stats: TreeStats = { spans: 0, calls: 0, inputTokens: 0, outputTokens: 0, replay: false };
  const stack = [...roots];
  while (stack.length > 0) {
    const n = stack.pop()!;
    stats.spans += 1;
    if (n.event_type !== "handoff") stats.calls += 1;
    stats.inputTokens += n.input_tokens ?? 0;
    stats.outputTokens += n.output_tokens ?? 0;
    const replay = n.attributes?.["telltale.replay"];
    if (replay === true || replay === "true" || replay === "1") stats.replay = true;
    stack.push(...n.children);
  }
  return stats;
}
