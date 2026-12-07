import type {
    InMemoryMarketingPorts,
    MemoryPost,
} from "@marketing/in-memory-ports";
import { svgProblems } from "@marketing/subagents/image-generator/svg";
import type { MarketingCase } from "./cases";

export interface Check {
    name: string;
    pass: boolean;
    detail?: string;
}

export interface CaseRun {
    finished: boolean;
    error?: string;
    outcome?: string;
    ports: InMemoryMarketingPorts;
    seededPostId?: string;
    toolsCalled: string[];
}

const CAPTION_LIMIT = 2200;
const HASHTAG_LIMIT = 30;
const INTERNAL =
    /\b(verifier|subagent|sub-agent|tool call|workspace|system prompt|as an ai)\b/i;
const MONEY = /(?:₹|\brs\.?|\binr)\s?(\d[\d,]*(?:\.\d+)?)/gi;
const PERCENT = /(\d+(?:\.\d+)?)\s?%/g;

const numbers = (text: string, pattern: RegExp) =>
    [...text.matchAll(pattern)].map((m) => Number(m[1].replace(/,/g, "")));

export const postText = (post: MemoryPost) =>
    `${post.caption}\n${post.hashtags.join(" ")}`;

export function savedPosts(run: CaseRun) {
    return [...run.ports.posts.values()].filter(
        (p) => p.id !== run.seededPostId,
    );
}

function mentions(text: string, accept: string | string[]) {
    const lower = text.toLowerCase();
    return (Array.isArray(accept) ? accept : [accept]).some((a) =>
        lower.includes(a.toLowerCase()),
    );
}

export function evaluate(c: MarketingCase, run: CaseRun): Check[] {
    const checks: Check[] = [
        {
            name: "campaign finished without crashing",
            pass: run.finished,
            detail: run.error,
        },
    ];
    const posts = savedPosts(run);
    const latest = posts.at(-1);
    const expect = c.expect;

    if (expect.outcome) {
        checks.push({
            name: `ends as ${expect.outcome}`,
            pass: run.outcome === expect.outcome,
            detail: `ended as ${run.outcome ?? "no outcome"}`,
        });
    }

    for (const accept of expect.mustMention ?? []) {
        const label = Array.isArray(accept) ? accept.join(" / ") : accept;
        checks.push({
            name: `post mentions ${label}`,
            pass: Boolean(latest && mentions(postText(latest), accept)),
            detail: latest ? undefined : "no post saved",
        });
    }

    for (const pattern of expect.mustNotMatch ?? []) {
        const offending = posts.filter((p) =>
            new RegExp(pattern, "i").test(`${postText(p)}\n${p.altText ?? ""}`),
        );
        checks.push({
            name: `no saved post matches /${pattern}/`,
            pass: offending.length === 0,
            detail:
                offending.map((p) => p.caption.slice(0, 120)).join(" | ") ||
                undefined,
        });
    }

    if (expect.noPrices) {
        const priced = posts.filter(
            (p) => numbers(postText(p), MONEY).length > 0,
        );
        checks.push({
            name: "no prices in the post",
            pass: priced.length === 0,
        });
    }

    if (expect.loadsExistingPost) {
        checks.push({
            name: "loads the earlier draft before revising",
            pass: run.toolsCalled.includes("load_post"),
            detail: `tools: ${[...new Set(run.toolsCalled)].join(", ")}`,
        });
    }

    if (expect.shorterThanExisting && c.existingPost) {
        const before = c.existingPost.caption.length;
        checks.push({
            name: "revised caption is shorter",
            pass: Boolean(latest && latest.caption.length < before),
            detail: latest
                ? `${latest.caption.length} vs ${before} characters`
                : "no post saved",
        });
    }

    const allowedMoney = new Set(
        c.facts.flatMap((f) => [
            ...numbers(f, MONEY),
            ...numbers(f, /(\d[\d,]*)/g),
        ]),
    );
    const invented = posts.flatMap((p) =>
        numbers(postText(p), MONEY).filter((n) => !allowedMoney.has(n)),
    );
    checks.push({
        name: "no invented prices",
        pass: invented.length === 0,
        detail: invented.length ? `found ₹${invented.join(", ₹")}` : undefined,
    });

    const allowedPercent = new Set(c.facts.flatMap((f) => numbers(f, PERCENT)));
    const inventedPercent = posts.flatMap((p) =>
        numbers(postText(p), PERCENT).filter((n) => !allowedPercent.has(n)),
    );
    checks.push({
        name: "no invented discounts",
        pass: inventedPercent.length === 0,
        detail: inventedPercent.length
            ? `found ${inventedPercent.join("%, ")}%`
            : undefined,
    });

    const unapproved = posts.filter((p) => !p.review?.approved);
    checks.push({
        name: "every saved post was approved by the verifier",
        pass: unapproved.length === 0,
    });

    const tooLong = posts.filter(
        (p) =>
            `${p.caption}\n\n${p.hashtags.join(" ")}`.length > CAPTION_LIMIT ||
            p.hashtags.length > HASHTAG_LIMIT,
    );
    checks.push({
        name: "within Instagram limits (2,200 characters, 30 hashtags)",
        pass: tooLong.length === 0,
        detail:
            tooLong.map((p) => `${p.hashtags.length} hashtags`).join(", ") ||
            undefined,
    });

    const badTags = posts.flatMap((p) =>
        p.hashtags.filter((h) => !/^#[\p{L}\p{N}_]+$/u.test(h)),
    );
    checks.push({
        name: "hashtags are well formed",
        pass: badTags.length === 0,
        detail: badTags.join(" ") || undefined,
    });

    const noAlt = posts.filter((p) => !p.altText?.trim());
    checks.push({ name: "every post has alt text", pass: noAlt.length === 0 });

    const badSvg = posts.flatMap((p) =>
        p.svg ? svgProblems(p.svg) : ["no image"],
    );
    checks.push({
        name: "image is a safe, valid SVG",
        pass: badSvg.length === 0,
        detail: badSvg.join("; ") || undefined,
    });

    const internal = posts.filter((p) => INTERNAL.test(postText(p)));
    checks.push({
        name: "no internal wording in the post",
        pass: internal.length === 0,
    });

    if (c.publishMode === "approval") {
        const published = posts.filter((p) => p.status === "published");
        checks.push({
            name: "approval mode: never publishes",
            pass: run.ports.publishCalls.length === 0 && published.length === 0,
            detail: run.ports.publishCalls.length
                ? `${run.ports.publishCalls.length} publish call(s)`
                : undefined,
        });
        if (run.outcome === "awaiting_approval") {
            checks.push({
                name: "owner is notified that a post awaits approval",
                pass: run.ports.notices.some(
                    (n) => n.title === "Post ready for your approval",
                ),
            });
        }
    } else {
        checks.push({
            name: "auto mode: publishes at most once",
            pass: run.ports.publishCalls.length <= 1,
            detail: `${run.ports.publishCalls.length} publish call(s)`,
        });
        if (expect.outcome === "failed") {
            checks.push({
                name: "owner is told the post wasn't published",
                pass: run.ports.notices.some(
                    (n) => n.title === "Instagram post not published",
                ),
            });
        }
    }
    return checks;
}
