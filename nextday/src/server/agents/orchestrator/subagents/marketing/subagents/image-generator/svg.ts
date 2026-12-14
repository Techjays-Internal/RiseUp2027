import "server-only";
import sharp from "sharp";

export const POST_SIZE = 1080;
const MAX_SVG_LENGTH = 60_000;

const FORBIDDEN = [
    { pattern: /<script/i, reason: "scripts are not allowed" },
    { pattern: /<foreignObject/i, reason: "foreignObject is not allowed" },
    {
        pattern: /<image/i,
        reason: "embedded images are not allowed; draw shapes and text instead",
    },
    {
        pattern: /\son[a-z]+\s*=/i,
        reason: "event handler attributes are not allowed",
    },
    {
        pattern: /(?:xlink:)?href\s*=\s*["'](?!#)/i,
        reason: "only internal #id references are allowed",
    },
    {
        pattern: /url\(\s*["']?(?!#)/i,
        reason: "only internal url(#id) references are allowed",
    },
    {
        pattern: /<!ENTITY|<!DOCTYPE/i,
        reason: "DOCTYPE and entities are not allowed",
    },
    { pattern: /@import/i, reason: "@import is not allowed" },
];

export function extractSvg(raw: string) {
    const start = raw.indexOf("<svg");
    const end = raw.lastIndexOf("</svg>");
    if (start === -1 || end === -1) return null;
    return raw.slice(start, end + "</svg>".length).trim();
}

export function svgProblems(svg: string) {
    const problems: string[] = [];
    if (svg.length > MAX_SVG_LENGTH)
        problems.push(
            `the SVG is too large (max ${MAX_SVG_LENGTH} characters)`,
        );
    if (!/xmlns\s*=\s*["']http:\/\/www\.w3\.org\/2000\/svg["']/.test(svg)) {
        problems.push(
            'the root <svg> needs xmlns="http://www.w3.org/2000/svg"',
        );
    }
    if (!/viewBox\s*=\s*["']0 0 1080 1080["']/.test(svg))
        problems.push('use viewBox="0 0 1080 1080"');
    for (const { pattern, reason } of FORBIDDEN)
        if (pattern.test(svg)) problems.push(reason);
    return problems;
}

export async function svgToJpeg(svg: string) {
    return sharp(Buffer.from(svg), { density: 144 })
        .resize(POST_SIZE, POST_SIZE, { fit: "contain", background: "#ffffff" })
        .flatten({ background: "#ffffff" })
        .jpeg({ quality: 90, mozjpeg: true })
        .toBuffer();
}
