/** Telltale wordmark: a signal glyph plus the name (inline SVG, no asset). */
export function Wordmark({ size = "md" }: { size?: "md" | "lg" }) {
  const big = size === "lg";
  return (
    <span className="inline-flex items-center gap-2" data-testid="wordmark">
      <svg
        aria-hidden="true"
        viewBox="0 0 24 24"
        className={big ? "h-9 w-9" : "h-6 w-6"}
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
      >
        <circle cx="12" cy="12" r="2.5" className="text-indigo-700" fill="currentColor" />
        <path
          d="M7.5 7.5a6.4 6.4 0 0 0 0 9M16.5 7.5a6.4 6.4 0 0 1 0 9"
          className="text-indigo-700"
        />
        <path
          d="M4.5 4.5a10.6 10.6 0 0 0 0 15M19.5 4.5a10.6 10.6 0 0 1 0 15"
          className="text-slate-500"
        />
      </svg>
      <span
        className={`font-semibold tracking-tight text-slate-900 ${big ? "text-4xl" : "text-lg"}`}
      >
        Telltale
      </span>
    </span>
  );
}
