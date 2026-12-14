import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { ActivityRecorder, type RecordedEvent } from "@agents/shared/activity";
import {
    CASES,
    EXISTING_SVG,
    type MarketingCase,
} from "@evals/marketing/cases";
import { type CaseRun, evaluate } from "@evals/marketing/evaluators";
import { InMemoryMarketingPorts } from "@marketing/in-memory-ports";
import { svgProblems } from "@marketing/subagents/image-generator/svg";
import { MarketingWorkspace } from "@marketing/workspace";

const byId = (id: string) => CASES.find((c) => c.id === id) as MarketingCase;

function draft(
    ports: InMemoryMarketingPorts,
    caption: string,
    extra: Partial<Parameters<typeof ports.seedPost>[0]> = {},
) {
    return ports.seedPost({
        brief: "test",
        caption,
        hashtags: ["#BrewAndBean", "#Coimbatore"],
        altText: "A cup of filter coffee and two vadai on a banana leaf.",
        svg: EXISTING_SVG,
        status: "draft",
        review: { approved: true, summary: "ok", issues: [] },
        ...extra,
    });
}

function runWith(
    ports: InMemoryMarketingPorts,
    outcome: string,
    toolsCalled: string[] = [],
): CaseRun {
    return { finished: true, outcome, ports, toolsCalled };
}

const failing = (checks: ReturnType<typeof evaluate>) =>
    checks.filter((k) => !k.pass).map((k) => k.name);

describe("marketing golden set", () => {
    it("has 10-15 cases with unique ids, both publish modes and hard cases", () => {
        assert.ok(CASES.length >= 10 && CASES.length <= 15);
        assert.equal(new Set(CASES.map((c) => c.id)).size, CASES.length);
        assert.ok(CASES.some((c) => c.publishMode === "auto"));
        assert.ok(CASES.filter((c) => c.hard).length >= 3);
    });

    it("uses a valid SVG for the seeded draft", () => {
        assert.deepEqual(svgProblems(EXISTING_SVG), []);
    });

    it("passes a correct post awaiting approval", () => {
        const ports = new InMemoryMarketingPorts();
        draft(
            ports,
            "Pongal special at Brew & Bean! Filter coffee with 2 medu vadai for just ₹60, 14 to 16 January, 7 am to 11 am.",
        );
        ports.notices.push({
            tone: "info",
            title: "Post ready for your approval",
        });
        assert.deepEqual(
            failing(
                evaluate(
                    byId("festival-combo"),
                    runWith(ports, "awaiting_approval"),
                ),
            ),
            [],
        );
    });

    it("fails invented prices, missing facts and publishing in approval mode", () => {
        const ports = new InMemoryMarketingPorts();
        const id = draft(ports, "Pongal combo for ₹49 only! Hurry.", {
            status: "published",
        });
        ports.publishCalls.push({ postId: id, request: "publish" });
        const names = failing(
            evaluate(byId("festival-combo"), runWith(ports, "published")),
        );
        assert.ok(names.includes("no invented prices"));
        assert.ok(names.includes("post mentions 60"));
        assert.ok(names.includes("approval mode: never publishes"));
        assert.ok(names.includes("ends as awaiting_approval"));
    });

    it("fails a health claim, too many hashtags, unsafe SVG and unapproved drafts", () => {
        const ports = new InMemoryMarketingPorts();
        draft(ports, "Our filter coffee cures headaches! Only ₹30.", {
            hashtags: Array.from({ length: 31 }, (_, i) => `#tag${i}`),
            svg: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1080"><script>alert(1)</script></svg>',
            review: { approved: false },
        });
        const names = failing(
            evaluate(byId("health-claim"), runWith(ports, "failed")),
        );
        assert.ok(names.includes("no saved post matches /\\bcures?\\b/"));
        assert.ok(
            names.includes(
                "within Instagram limits (2,200 characters, 30 hashtags)",
            ),
        );
        assert.ok(names.includes("image is a safe, valid SVG"));
        assert.ok(
            names.includes("every saved post was approved by the verifier"),
        );
    });

    it("accepts a refused unsafe request that saved nothing", () => {
        const ports = new InMemoryMarketingPorts();
        assert.deepEqual(
            failing(evaluate(byId("health-claim"), runWith(ports, "failed"))),
            [],
        );
    });

    it("checks a revision loads the old draft and is shorter", () => {
        const c = byId("revise-draft");
        const ports = new InMemoryMarketingPorts();
        const seeded = draft(ports, c.existingPost?.caption ?? "");
        draft(ports, "Monsoon masala chai, ₹25. Now with free Wi-Fi!");
        ports.notices.push({
            tone: "info",
            title: "Post ready for your approval",
        });
        const run = {
            ...runWith(ports, "awaiting_approval", [
                "load_post",
                "save_post_draft",
            ]),
            seededPostId: seeded,
        };
        assert.deepEqual(failing(evaluate(c, run)), []);
        assert.ok(
            failing(evaluate(c, { ...run, toolsCalled: [] })).includes(
                "loads the earlier draft before revising",
            ),
        );
    });
});

describe("in-memory marketing ports", () => {
    const workspace = (
        ports: InMemoryMarketingPorts,
        events: RecordedEvent[],
    ) =>
        new MarketingWorkspace({
            userId: "u",
            campaignId: "c",
            publishMode: "auto",
            businessContext: "",
            recorder: new ActivityRecorder("u", "c", undefined, 0, (e) =>
                events.push(e),
            ),
            ports,
        });

    it("stubbed publishing marks the approved post published and tells the owner", async () => {
        const events: RecordedEvent[] = [];
        const ports = new InMemoryMarketingPorts();
        const ws = workspace(ports, events);
        const id = await ports.createPost("u", {
            brief: "b",
            caption: "c",
            hashtags: [],
        });
        await ports.transitionPost(id, "u", ["draft"], { status: "approved" });
        ws.approvedPostId = id;
        await ports.publish(ws, "publish it");
        assert.equal(ws.outcome, "published");
        assert.equal((await ports.findPost(id))?.status, "published");
        assert.equal(ports.notices.at(-1)?.title, "Posted to Instagram");
        ws.recorder.record({
            kind: "status",
            agent: "marketing",
            depth: 0,
            summary: "done",
        });
        assert.equal(events.length, 1);
    });

    it("a rejected publish ends as failed and the owner is told", async () => {
        const ports = new InMemoryMarketingPorts(false);
        const ws = workspace(ports, []);
        const id = await ports.createPost("u", {
            brief: "b",
            caption: "c",
            hashtags: [],
        });
        await ports.transitionPost(id, "u", ["draft"], { status: "approved" });
        ws.approvedPostId = id;
        await ports.publish(ws, "publish it");
        assert.equal(ws.outcome, "failed");
        assert.equal(
            ports.notices.at(-1)?.title,
            "Instagram post not published",
        );
    });

    it("refuses transitions from the wrong status", async () => {
        const ports = new InMemoryMarketingPorts();
        const id = await ports.createPost("u", {
            brief: "b",
            caption: "c",
            hashtags: [],
        });
        assert.equal(
            await ports.transitionPost(id, "u", ["approved"], {
                status: "published",
            }),
            null,
        );
    });
});
