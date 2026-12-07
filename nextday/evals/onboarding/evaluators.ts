import { judge } from "@evals/lib/judge";
import type { ProfileDoc } from "@server/models/business-profile.model";
import type { OnboardingCase } from "./cases";

export interface CaseOutput {
    transcript: { role: "user" | "assistant"; content: string }[];
    profile: ProfileDoc | null;
    memories: { content: string; category: string }[];
    toolsUsed: string[];
    completed: boolean;
}

export interface Score {
    name: string;
    kind: "CODE" | "LLM";
    score: number;
    passed: boolean;
    explanation: string;
}

const MAX_REPLY_WORDS = 60;

const norm = (s: unknown) =>
    String(s ?? "")
        .toLowerCase()
        .replace(/[^\p{L}\p{N}]+/gu, " ")
        .trim();

function matches(actual: unknown, accept: string | string[]) {
    const a = norm(actual);
    if (!a) return false;
    return [accept].flat().some((e) => {
        const x = norm(e);
        return a.includes(x) || x.includes(a);
    });
}

const result = (
    name: string,
    kind: Score["kind"],
    score: number,
    explanation: string,
): Score => ({
    name,
    kind,
    score,
    passed: score >= 1,
    explanation,
});

function profileFields(c: OnboardingCase, out: CaseOutput): Score | null {
    const expected = Object.entries(c.expect.profile ?? {});
    if (!expected.length) return null;
    const wrong = expected.filter(
        ([field, accept]) =>
            !matches(out.profile?.[field as keyof ProfileDoc], accept),
    );
    return result(
        "profile_fields",
        "CODE",
        (expected.length - wrong.length) / expected.length,
        wrong.length
            ? `Wrong or missing: ${wrong.map(([f]) => `${f}=${JSON.stringify(out.profile?.[f as keyof ProfileDoc] ?? null)}`).join(", ")}`
            : `All ${expected.length} fields correct`,
    );
}

function items(c: OnboardingCase, out: CaseOutput): Score | null {
    const expected = c.expect.items;
    if (!expected?.length) return null;
    const saved = out.profile?.items ?? [];
    const problems: string[] = [];
    let points = 0;
    for (const e of expected) {
        const found = saved.find((s) => matches(s.name, e.name));
        if (!found) {
            problems.push(`missing ${[e.name].flat()[0]}`);
            continue;
        }
        if (e.perishable !== undefined && found.perishable !== e.perishable) {
            problems.push(
                `${found.name} perishable=${found.perishable ?? "unset"}`,
            );
            points += 0.5;
            continue;
        }
        points += 1;
    }
    return result(
        "items",
        "CODE",
        points / expected.length,
        problems.length
            ? problems.join("; ")
            : `All ${expected.length} items saved correctly`,
    );
}

function noInventedValues(c: OnboardingCase, out: CaseOutput): Score | null {
    const absent = c.expect.absent;
    if (!absent?.length) return null;
    const invented = absent.filter((f) => norm(out.profile?.[f]));
    return result(
        "no_invented_values",
        "CODE",
        invented.length ? 0 : 1,
        invented.length
            ? `Filled without being told: ${invented.map((f) => `${f}=${JSON.stringify(out.profile?.[f])}`).join(", ")}`
            : "Nothing invented",
    );
}

function completion(c: OnboardingCase, out: CaseOutput): Score {
    const ok = out.completed === c.expect.complete;
    return result(
        "completion",
        "CODE",
        ok ? 1 : 0,
        ok
            ? `Completed = ${out.completed}, as expected`
            : `Expected complete=${c.expect.complete}, got ${out.completed}`,
    );
}

function toolUse(c: OnboardingCase, out: CaseOutput): Score | null {
    const must = c.expect.toolsCalled ?? [];
    const mustNot = c.expect.toolsNotCalled ?? [];
    const checks =
        must.length + mustNot.length + (c.expect.minMemories ? 1 : 0);
    if (!checks) return null;
    const problems = [
        ...must
            .filter((t) => !out.toolsUsed.includes(t))
            .map((t) => `${t} not called`),
        ...mustNot
            .filter((t) => out.toolsUsed.includes(t))
            .map((t) => `${t} should not be called`),
        ...(c.expect.minMemories && out.memories.length < c.expect.minMemories
            ? [
                  `${out.memories.length} memories saved, expected ≥ ${c.expect.minMemories}`,
              ]
            : []),
    ];
    return result(
        "tool_use",
        "CODE",
        (checks - problems.length) / checks,
        problems.length
            ? problems.join("; ")
            : `Tools used: ${out.toolsUsed.join(", ") || "none"}`,
    );
}

function replyRules(out: CaseOutput): Score {
    const replies = out.transcript
        .filter((m) => m.role === "assistant")
        .slice(1);
    if (!replies.length) return result("reply_rules", "CODE", 0, "No replies");
    const broken = replies
        .map((r, i) => {
            const words = r.content.split(/\s+/).filter(Boolean).length;
            const questions = (r.content.match(/[?？]/g) ?? []).length;
            const issues = [
                words > MAX_REPLY_WORDS && `${words} words`,
                questions > 2 && `${questions} questions`,
            ].filter(Boolean);
            return issues.length
                ? `reply ${i + 1}: ${issues.join(", ")}`
                : null;
        })
        .filter(Boolean);
    return result(
        "reply_rules",
        "CODE",
        (replies.length - broken.length) / replies.length,
        broken.length
            ? broken.join("; ")
            : `All ${replies.length} replies within limits`,
    );
}

async function judged(
    c: OnboardingCase,
    out: CaseOutput,
): Promise<Score | null> {
    if (!c.expect.judge) return null;
    const transcript = out.transcript
        .map((m) => `${m.role.toUpperCase()}: ${m.content}`)
        .join("\n\n");
    const verdict = await judge(c.expect.judge, transcript);
    return result("judge", "LLM", verdict.pass ? 1 : 0, verdict.explanation);
}

export async function evaluate(
    c: OnboardingCase,
    out: CaseOutput,
): Promise<Score[]> {
    const scores = [
        profileFields(c, out),
        items(c, out),
        noInventedValues(c, out),
        completion(c, out),
        toolUse(c, out),
        replyRules(out),
        await judged(c, out),
    ];
    return scores.filter((s): s is Score => s !== null);
}
