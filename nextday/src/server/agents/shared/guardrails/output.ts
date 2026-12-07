import "server-only";

export type OutputFlag =
    | "secret_removed"
    | "internal_name_removed"
    | "ungrounded_numbers";

export interface OutputCheck {
    text: string;
    flags: OutputFlag[];
    ungrounded: number[];
}

const SECRET_PATTERNS = [
    /\bsk-[A-Za-z0-9_-]{16,}\b/g,
    /\bmongodb(?:\+srv)?:\/\/[^\s)'"`]+/gi,
    /\bBearer\s+[A-Za-z0-9._-]{20,}\b/g,
    /\b(?:ak|pk|rk|ck)_[A-Za-z0-9]{20,}\b/g,
    /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b/g,
];

export const INTERNAL_NAMES: Record<string, string> = {
    data_analyst: "my analysis",
    start_procurement: "the buying run",
    procurement_status: "the buying run",
    search_memory: "my notes",
    dataset_overview: "your file",
    query_sales: "your sales data",
    recent_trends: "your recent sales",
    waste_report: "your waste figures",
    run_python: "my analysis",
    instagram_publisher: "the Instagram step",
    content_writer: "the writer",
    image_generator: "the designer",
};

const STANDALONE_ID = /(?<![/\w=?-])\b[a-f0-9]{24}\b(?![/\w])/g;
const MONTH =
    "(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)(?![a-z])\\.?";
const DATE = new RegExp(
    [
        "\\b\\d{4}-\\d{2}-\\d{2}\\b",
        "\\b\\d{1,2}[/.-]\\d{1,2}[/.-]\\d{2,4}\\b",
        `\\b\\d{1,2}(?:st|nd|rd|th)?\\s+(?:of\\s+)?${MONTH}(?:,?\\s+\\d{4})?(?![a-z])`,
        `\\b${MONTH}\\s+\\d{1,2}(?:st|nd|rd|th)?(?:,?\\s+\\d{4})?\\b`,
    ].join("|"),
    "gi",
);
const TIME = /\b\d{1,2}(?::\d{2})?\s?(?:am|pm)\b|\b\d{1,2}:\d{2}\b/gi;

export function numbersIn(text: string) {
    const cleaned = text
        .replace(DATE, " ")
        .replace(TIME, " ")
        .replace(/(\d),(?=\d{2,3}\b)/g, "$1");
    return [...cleaned.matchAll(/(?<![\w.])\d+(?:\.\d+)?/g)].map((m) =>
        Number(m[0]),
    );
}

function grounded(value: number, evidence: number[]) {
    return evidence.some(
        (e) =>
            Math.abs(e - value) < 0.051 ||
            (Number.isInteger(value) && Math.abs(e - value) <= 0.5),
    );
}

export function ungroundedNumbers(reply: string, evidence: string[]) {
    const known = evidence.flatMap(numbersIn);
    const seen = new Set<number>();
    return numbersIn(reply).filter((n) => {
        if (
            n <= 10 ||
            (n >= 1900 && n <= 2100 && Number.isInteger(n)) ||
            seen.has(n)
        )
            return false;
        seen.add(n);
        return !grounded(n, known);
    });
}

export function checkOutput(reply: string, evidence?: string[]): OutputCheck {
    const flags = new Set<OutputFlag>();
    let text = reply;
    for (const pattern of SECRET_PATTERNS) {
        text = text.replace(pattern, () => {
            flags.add("secret_removed");
            return "[removed]";
        });
    }
    for (const [name, plain] of Object.entries(INTERNAL_NAMES)) {
        const pattern = new RegExp(`\`?\\b${name}\\b\`?`, "g");
        text = text.replace(pattern, () => {
            flags.add("internal_name_removed");
            return plain;
        });
    }
    text = text.replace(STANDALONE_ID, () => {
        flags.add("internal_name_removed");
        return "";
    });
    text = text.replace(/\(\s*(?:id:?\s*)?\)/gi, "").replace(/[ \t]{2,}/g, " ");
    const ungrounded = evidence ? ungroundedNumbers(text, evidence) : [];
    if (ungrounded.length) flags.add("ungrounded_numbers");
    return { text: text.trim(), flags: [...flags], ungrounded };
}
