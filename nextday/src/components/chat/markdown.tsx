import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

interface Line {
    id: string;
    text: string;
}

type Block =
    | { kind: "p"; key: number; lines: Line[] }
    | { kind: "h"; key: number; level: number; text: string }
    | { kind: "ul" | "ol"; key: number; items: Line[] }
    | { kind: "code"; key: number; text: string }
    | { kind: "quote"; key: number; lines: Line[] }
    | {
          kind: "table";
          key: number;
          head: Line[];
          rows: { id: string; cells: Line[] }[];
      }
    | { kind: "hr"; key: number };

const BULLET = /^\s*[-*+]\s+/;
const NUMBERED = /^\s*\d+[.)]\s+/;
const HEADING = /^(#{1,6})\s+(.*)$/;
const RULE = /^(-{3,}|\*{3,}|_{3,})$/;
const TABLE_DIVIDER = /^\|?\s*:?-{2,}/;

const cells = (row: string, lineNo: number): Line[] =>
    row
        .trim()
        .replace(/^\|/, "")
        .replace(/\|$/, "")
        .split("|")
        .map((text, col) => ({ id: `${lineNo}:${col}`, text: text.trim() }));

const startsBlock = (line: string, next?: string) => {
    const t = line.trim();
    return (
        t.startsWith("```") ||
        HEADING.test(t) ||
        RULE.test(t) ||
        BULLET.test(line) ||
        NUMBERED.test(line) ||
        t.startsWith(">") ||
        (t.startsWith("|") &&
            next !== undefined &&
            TABLE_DIVIDER.test(next.trim()))
    );
};

function parseBlocks(source: string): Block[] {
    const lines = source.replace(/\r\n/g, "\n").split("\n");
    const blocks: Block[] = [];
    let i = 0;
    while (i < lines.length) {
        const line = lines[i];
        const t = line.trim();
        const key = i;
        if (!t) {
            i++;
            continue;
        }
        if (t.startsWith("```")) {
            const body: string[] = [];
            i++;
            while (i < lines.length && !lines[i].trim().startsWith("```"))
                body.push(lines[i++]);
            i++;
            blocks.push({ kind: "code", key, text: body.join("\n") });
            continue;
        }
        const heading = t.match(HEADING);
        if (heading) {
            blocks.push({
                kind: "h",
                key,
                level: heading[1].length,
                text: heading[2],
            });
            i++;
            continue;
        }
        if (RULE.test(t)) {
            blocks.push({ kind: "hr", key });
            i++;
            continue;
        }
        if (
            t.startsWith("|") &&
            i + 1 < lines.length &&
            TABLE_DIVIDER.test(lines[i + 1].trim())
        ) {
            const head = cells(t, i);
            const rows: { id: string; cells: Line[] }[] = [];
            i += 2;
            while (i < lines.length && lines[i].trim().startsWith("|")) {
                rows.push({ id: String(i), cells: cells(lines[i], i) });
                i++;
            }
            blocks.push({ kind: "table", key, head, rows });
            continue;
        }
        const marker = BULLET.test(line)
            ? BULLET
            : NUMBERED.test(line)
              ? NUMBERED
              : null;
        if (marker) {
            const items: Line[] = [];
            while (i < lines.length && lines[i].trim()) {
                if (BULLET.test(lines[i]) || NUMBERED.test(lines[i])) {
                    items.push({
                        id: String(i),
                        text: lines[i].replace(
                            BULLET.test(lines[i]) ? BULLET : NUMBERED,
                            "",
                        ),
                    });
                } else if (/^\s+/.test(lines[i]) && items.length) {
                    items[items.length - 1].text += ` ${lines[i].trim()}`;
                } else break;
                i++;
            }
            blocks.push({ kind: marker === BULLET ? "ul" : "ol", key, items });
            continue;
        }
        if (t.startsWith(">")) {
            const quoted: Line[] = [];
            while (i < lines.length && lines[i].trim().startsWith(">")) {
                quoted.push({
                    id: String(i),
                    text: lines[i].trim().replace(/^>\s?/, ""),
                });
                i++;
            }
            blocks.push({ kind: "quote", key, lines: quoted });
            continue;
        }
        const paragraph: Line[] = [];
        while (
            i < lines.length &&
            lines[i].trim() &&
            (paragraph.length === 0 || !startsBlock(lines[i], lines[i + 1]))
        ) {
            paragraph.push({ id: String(i), text: lines[i].trim() });
            i++;
        }
        blocks.push({ kind: "p", key, lines: paragraph });
    }
    return blocks;
}

const INLINE =
    /`([^`]+)`|\*\*([^*]+)\*\*|__([^_]+)__|\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)|(?<!\w)\*([^*\s][^*]*?)\*(?!\w)|(?<!\w)_([^_\s][^_]*?)_(?!\w)/g;

function inline(text: string): ReactNode[] {
    const out: ReactNode[] = [];
    let last = 0;
    for (const m of text.matchAll(INLINE)) {
        const at = m.index;
        if (at > last) out.push(text.slice(last, at));
        if (m[1] !== undefined) {
            out.push(
                <code
                    key={at}
                    className="rounded bg-surface-muted px-1 py-0.5 font-mono text-[0.85em] text-ink"
                >
                    {m[1]}
                </code>,
            );
        } else if (m[2] !== undefined || m[3] !== undefined) {
            out.push(
                <strong key={at} className="font-semibold text-ink">
                    {inline(m[2] ?? m[3])}
                </strong>,
            );
        } else if (m[4] !== undefined) {
            out.push(
                <a
                    key={at}
                    href={m[5]}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="font-medium text-primary underline decoration-primary/30 underline-offset-2 hover:decoration-primary"
                >
                    {inline(m[4])}
                </a>,
            );
        } else {
            out.push(<em key={at}>{inline(m[6] ?? m[7])}</em>);
        }
        last = at + m[0].length;
    }
    if (last < text.length) out.push(text.slice(last));
    return out;
}

const HEADING_CLASS = [
    "text-base font-semibold",
    "text-[15px] font-semibold",
    "text-sm font-semibold",
];

function renderBlock(block: Block): ReactNode {
    switch (block.kind) {
        case "p":
            return (
                <p key={block.key}>
                    {block.lines.flatMap((line, n) =>
                        n === 0
                            ? inline(line.text)
                            : [
                                  <br key={`br-${line.id}`} />,
                                  ...inline(line.text),
                              ],
                    )}
                </p>
            );
        case "h":
            return (
                <p
                    key={block.key}
                    className={cn(
                        "text-ink",
                        HEADING_CLASS[Math.min(block.level, 3) - 1],
                    )}
                >
                    {inline(block.text)}
                </p>
            );
        case "ul":
        case "ol": {
            const List = block.kind;
            return (
                <List
                    key={block.key}
                    className={cn(
                        "space-y-1 pl-5",
                        block.kind === "ul" ? "list-disc" : "list-decimal",
                    )}
                >
                    {block.items.map((item) => (
                        <li key={item.id} className="marker:text-faint">
                            {inline(item.text)}
                        </li>
                    ))}
                </List>
            );
        }
        case "code":
            return (
                <pre
                    key={block.key}
                    className="overflow-x-auto rounded-xl bg-ink px-3 py-2.5 font-mono text-xs leading-relaxed text-white"
                >
                    {block.text}
                </pre>
            );
        case "quote":
            return (
                <blockquote
                    key={block.key}
                    className="border-l-2 border-gold pl-3 text-muted"
                >
                    {block.lines.map((line) => (
                        <p key={line.id}>{inline(line.text)}</p>
                    ))}
                </blockquote>
            );
        case "table":
            return (
                <div
                    key={block.key}
                    className="overflow-x-auto rounded-xl border border-line"
                >
                    <table className="w-full text-left text-[13px]">
                        <thead className="bg-surface-muted/70 text-ink">
                            <tr>
                                {block.head.map((cell) => (
                                    <th
                                        key={cell.id}
                                        className="px-3 py-2 font-semibold"
                                    >
                                        {inline(cell.text)}
                                    </th>
                                ))}
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-line">
                            {block.rows.map((row) => (
                                <tr key={row.id}>
                                    {row.cells.map((cell) => (
                                        <td key={cell.id} className="px-3 py-2">
                                            {inline(cell.text)}
                                        </td>
                                    ))}
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            );
        case "hr":
            return <hr key={block.key} className="border-line" />;
    }
}

export function Markdown({
    children,
    className,
}: {
    children: string;
    className?: string;
}) {
    return (
        <div className={cn("space-y-2.5", className)}>
            {parseBlocks(children).map(renderBlock)}
        </div>
    );
}
