import "server-only";
import { spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
import { dataEnv } from "@server/config/env";

const MARKER = "\n__SANDBOX_RESULT__\n";
export const MAX_CODE_CHARS = 8000;
const MAX_OUTPUT_BYTES = 12_000_000;

export const CHART_PALETTE = ["#5b4632", "#c8792c", "#8aa05a", "#7a5a1c"];

const HOUSE_STYLE = [
    `BRAND = "${CHART_PALETTE[0]}"`,
    `PALETTE = ${JSON.stringify(CHART_PALETTE)}`,
    "from cycler import cycler as _cycler",
    'plt.rcParams.update({"axes.prop_cycle": _cycler(color=PALETTE), "axes.edgecolor": "#d6ccbd", "grid.color": "#e8e1d6", "text.color": "#2a2018", "axes.labelcolor": "#4a3d31", "xtick.color": "#7a6d60", "ytick.color": "#7a6d60"})',
].join("; ");

export interface SandboxResult {
    ok: boolean;
    stdout: string;
    result: string | null;
    error: string | null;
    images: string[];
    durationMs: number;
}

const failed = (error: string, durationMs = 0): SandboxResult => ({
    ok: false,
    stdout: "",
    result: null,
    error,
    images: [],
    durationMs,
});

function dockerArgs(name: string) {
    const cfg = dataEnv();
    return [
        "run",
        "--rm",
        "-i",
        "--name",
        name,
        "--network",
        "none",
        "--read-only",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=64m",
        "--user",
        "10001:10001",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--memory",
        cfg.SANDBOX_MEMORY,
        "--memory-swap",
        cfg.SANDBOX_MEMORY,
        "--cpus",
        cfg.SANDBOX_CPUS,
        "--pids-limit",
        "64",
        cfg.SANDBOX_IMAGE,
    ];
}

export function runPython(
    code: string,
    files: Record<string, string>,
): Promise<SandboxResult> {
    const cfg = dataEnv();
    if (!cfg.SANDBOX_ENABLED)
        return Promise.resolve(
            failed("Python analysis is turned off on this server."),
        );
    if (code.length > MAX_CODE_CHARS) {
        return Promise.resolve(
            failed(`Code is too long (max ${MAX_CODE_CHARS} characters).`),
        );
    }
    const payload = JSON.stringify({ code: `${HOUSE_STYLE}\n${code}`, files });
    const name = `nextday-sandbox-${randomUUID().slice(0, 12)}`;
    const started = Date.now();

    return new Promise((resolve) => {
        const child = spawn("docker", dockerArgs(name), {
            stdio: ["pipe", "pipe", "pipe"],
        });
        const out: Buffer[] = [];
        const err: Buffer[] = [];
        let size = 0;
        let settled = false;
        const finish = (result: SandboxResult) => {
            if (settled) return;
            settled = true;
            clearTimeout(timer);
            resolve(result);
        };
        const kill = () =>
            spawn("docker", ["kill", name], { stdio: "ignore" }).on(
                "error",
                () => undefined,
            );
        const timer = setTimeout(() => {
            kill();
            child.kill("SIGKILL");
            finish(
                failed(
                    `Timed out after ${cfg.SANDBOX_TIMEOUT_S}s. Simplify the computation.`,
                    Date.now() - started,
                ),
            );
        }, cfg.SANDBOX_TIMEOUT_S * 1000);

        child.on("error", (error: NodeJS.ErrnoException) => {
            finish(
                failed(
                    error.code === "ENOENT"
                        ? "Docker is not available, so Python analysis can't run."
                        : `Couldn't start the sandbox: ${error.message}`,
                ),
            );
        });
        child.stdout.on("data", (chunk: Buffer) => {
            size += chunk.length;
            if (size > MAX_OUTPUT_BYTES) {
                kill();
                child.kill("SIGKILL");
                finish(
                    failed(
                        "The analysis produced too much output. Print less or aggregate first.",
                    ),
                );
                return;
            }
            out.push(chunk);
        });
        child.stderr.on("data", (chunk: Buffer) => err.push(chunk));
        child.on("close", (exitCode) => {
            const durationMs = Date.now() - started;
            const text = Buffer.concat(out).toString("utf8");
            const at = text.lastIndexOf(MARKER);
            if (at === -1) {
                let message = Buffer.concat(err).toString("utf8").trim();
                if (exitCode === 137)
                    message =
                        "The analysis ran out of memory. Work on fewer rows or aggregate first.";
                else if (/Unable to find image|No such image/.test(message)) {
                    message = `The sandbox image ${cfg.SANDBOX_IMAGE} is missing. Build it with: docker compose --profile tools build sandbox`;
                }
                finish(
                    failed(
                        message.slice(-1500) ||
                            `The sandbox exited with code ${exitCode}.`,
                        durationMs,
                    ),
                );
                return;
            }
            try {
                const data = JSON.parse(text.slice(at + MARKER.length)) as Omit<
                    SandboxResult,
                    "durationMs"
                >;
                finish({
                    ok: Boolean(data.ok),
                    stdout: data.stdout ?? "",
                    result: data.result ?? null,
                    error: data.error
                        ? data.error.replace(
                              /("<analysis>", line )(\d+)/g,
                              (_, head, n) =>
                                  `${head}${Math.max(1, Number(n) - 1)}`,
                          )
                        : null,
                    images: data.images ?? [],
                    durationMs,
                });
            } catch {
                finish(
                    failed(
                        "The sandbox returned an unreadable result.",
                        durationMs,
                    ),
                );
            }
        });
        child.stdin.on("error", () => undefined);
        child.stdin.end(payload);
    });
}

export function sandboxStatus(): Promise<
    "ready" | "missing_image" | "no_docker" | "disabled"
> {
    const cfg = dataEnv();
    if (!cfg.SANDBOX_ENABLED) return Promise.resolve("disabled");
    return new Promise((resolve) => {
        const child = spawn("docker", ["image", "inspect", cfg.SANDBOX_IMAGE], {
            stdio: "ignore",
        });
        child.on("error", () => resolve("no_docker"));
        child.on("close", (code) =>
            resolve(code === 0 ? "ready" : "missing_image"),
        );
    });
}
