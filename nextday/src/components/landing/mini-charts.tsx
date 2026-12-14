export function Gauge({ value, label }: { value: number; label: string }) {
    const len = Math.PI * 70;
    return (
        <svg
            viewBox="0 0 180 100"
            className="w-full"
            role="img"
            aria-label={label}
        >
            <path
                d="M20 90 A70 70 0 0 1 160 90"
                fill="none"
                className="stroke-line"
                strokeWidth="14"
                strokeLinecap="round"
            />
            <path
                d="M20 90 A70 70 0 0 1 160 90"
                fill="none"
                className="stroke-accent transition-[stroke-dasharray] duration-500 ease-out"
                strokeWidth="14"
                strokeLinecap="round"
                strokeDasharray={`${len * Math.min(Math.max(value, 0.02), 1)} ${len}`}
            />
        </svg>
    );
}

export function Wave() {
    return (
        <svg
            viewBox="0 0 200 24"
            className="absolute inset-x-0 top-0 h-6 w-full"
            preserveAspectRatio="none"
            aria-hidden
        >
            <path
                d="M0 14 C 40 2, 70 24, 110 12 S 170 4, 200 12 L200 0 L0 0 Z"
                className="fill-white/85"
            />
        </svg>
    );
}
