import { existsSync, readFileSync, statSync } from "node:fs";
import { fileURLToPath } from "node:url";

const ROOT = new URL("../../", import.meta.url);
const CANDIDATES = ["", ".ts", ".tsx", "/index.ts"];

const ALIASES = Object.entries(
    JSON.parse(readFileSync(new URL("tsconfig.json", ROOT), "utf8"))
        .compilerOptions.paths,
)
    .map(([alias, [target]]) => [
        alias.replace(/\*$/, ""),
        new URL(target.replace(/\*$/, ""), ROOT),
    ])
    .sort(([a], [b]) => b.length - a.length);

function findFile(url) {
    for (const suffix of CANDIDATES) {
        const candidate = new URL(url.href + suffix);
        const path = fileURLToPath(candidate);
        if (existsSync(path) && statSync(path).isFile()) return candidate.href;
    }
    return null;
}

export async function resolve(specifier, context, nextResolve) {
    const alias = ALIASES.find(([prefix]) => specifier.startsWith(prefix));
    if (alias) {
        const url = findFile(
            new URL(specifier.slice(alias[0].length), alias[1]),
        );
        if (url) return { url, shortCircuit: true };
    }
    const fromTs =
        context.parentURL?.startsWith("file:") &&
        /\.tsx?$/.test(context.parentURL);
    if (fromTs && (specifier.startsWith("./") || specifier.startsWith("../"))) {
        const url = findFile(new URL(specifier, context.parentURL));
        if (url) return { url, shortCircuit: true };
    }
    try {
        return await nextResolve(specifier, context);
    } catch (error) {
        const bare =
            !specifier.startsWith(".") &&
            !specifier.startsWith("/") &&
            !specifier.includes(":");
        if (
            error?.code !== "ERR_MODULE_NOT_FOUND" ||
            !bare ||
            specifier.endsWith(".js")
        )
            throw error;
        return nextResolve(`${specifier}.js`, context);
    }
}
