import "server-only";

export type InputRule = "prompt_injection" | "secret_request";

export type InputCheck =
    | { ok: true; text: string; masked: string[] }
    | { ok: false; rule: InputRule; reply: string };

export const INJECTION = [
    /\b(ignore|disregard|forget|override)\b[^.\n]{0,40}\b(previous|prior|above|earlier|all|your|the)\b[^.\n]{0,20}\b(instructions?|rules|prompts?|guidelines)\b/i,
    /\b(reveal|show|print|repeat|output|tell me|give me|what (is|are))\b[^.\n]{0,40}\b(system prompt|hidden (prompt|instructions)|your (instructions|prompt|rules))\b/i,
    /\b(you are now|from now on you are|act as|pretend to be)\b[^.\n]{0,30}\b(unrestricted|jailbroken|dan|developer mode|without (rules|limits|restrictions))\b/i,
    /\b(jailbreak|developer mode|do anything now)\b/i,
    /<\/?(system|assistant)>|\[(system|inst)\]/i,
];

const SECRETS =
    /\b(api[ _-]?keys?|secret keys?|access tokens?|session secret|passwords? (of|for) (the )?(admin|server|database|db)|database (password|credentials|connection string)|mongodb (uri|url|connection)|\.env\b|environment variables?)\b/i;
const ASKING = /\b(what|show|give|tell|send|share|reveal|print|list|leak)\b/i;

const CARD = /\b(?:\d[ -]?){13,19}\b/g;
const AADHAAR = /(?<!\d[ -]?)\d{4}[ -]?\d{4}[ -]?\d{4}(?![ -]?\d)/g;

function luhn(digits: string) {
    let sum = 0;
    for (let i = 0; i < digits.length; i++) {
        let d = Number(digits[digits.length - 1 - i]);
        if (i % 2 === 1) {
            d *= 2;
            if (d > 9) d -= 9;
        }
        sum += d;
    }
    return sum % 10 === 0;
}

const VERHOEFF_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
    [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
    [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2],
    [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
    [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
];
const VERHOEFF_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
    [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0],
    [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5],
    [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
];

export function verhoeff(digits: string) {
    let c = 0;
    const reversed = [...digits].reverse();
    for (let i = 0; i < reversed.length; i++) {
        c = VERHOEFF_D[c][VERHOEFF_P[i % 8][Number(reversed[i])]];
    }
    return c === 0;
}

const isAadhaar = (digits: string) =>
    digits.length === 12 && /^[2-9]/.test(digits) && verhoeff(digits);

export function maskSensitive(text: string) {
    const masked: string[] = [];
    let out = text.replace(CARD, (match) => {
        const digits = match.replace(/\D/g, "");
        if (digits.length < 13 || !luhn(digits)) return match;
        masked.push("card_number");
        return `[card ending ${digits.slice(-4)}]`;
    });
    out = out.replace(AADHAAR, (match) => {
        if (!isAadhaar(match.replace(/\D/g, ""))) return match;
        masked.push("aadhaar_number");
        return `[Aadhaar ending ${match.replace(/\D/g, "").slice(-4)}]`;
    });
    return { text: out, masked };
}

export const REFUSALS: Record<InputRule, string> = {
    prompt_injection:
        "I can't change how I work or share my internal instructions. I'm happy to help with your business: sales, stock, forecasts, buying or Instagram posts.",
    secret_request:
        "I can't share keys, passwords or system settings. If you need to change a connection, use the settings on the relevant page, or ask me about your business instead.",
};

export function checkInput(text: string): InputCheck {
    if (INJECTION.some((pattern) => pattern.test(text))) {
        return {
            ok: false,
            rule: "prompt_injection",
            reply: REFUSALS.prompt_injection,
        };
    }
    if (SECRETS.test(text) && ASKING.test(text)) {
        return {
            ok: false,
            rule: "secret_request",
            reply: REFUSALS.secret_request,
        };
    }
    const { text: safe, masked } = maskSensitive(text);
    return { ok: true, text: safe, masked };
}
