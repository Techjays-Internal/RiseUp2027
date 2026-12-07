import { Check, Leaf } from "lucide-react";
import type { BusinessProfileView } from "@/lib/api-types";
import { cn } from "@/lib/cn";

const FIELDS: {
    key: keyof BusinessProfileView;
    label: string;
    required?: boolean;
}[] = [
    { key: "owner_name", label: "Your name", required: true },
    { key: "business_name", label: "Business", required: true },
    { key: "business_type", label: "Type", required: true },
    { key: "city", label: "City" },
    { key: "opening_hours", label: "Hours" },
    { key: "preferred_language", label: "Language" },
];

export function ProfilePanel({
    profile,
}: {
    profile: BusinessProfileView | null;
}) {
    const filled =
        FIELDS.filter((f) => profile?.[f.key]).length +
        (profile?.items?.length ? 1 : 0);
    const total = FIELDS.length + 1;
    const pct = Math.round((filled / total) * 100);

    return (
        <div className="flex h-full flex-col">
            <p className="font-medium">Your business</p>
            <p className="text-xs text-muted">Saved as you chat</p>

            <div className="mt-4 flex items-center justify-between text-xs text-muted">
                <span>Profile</span>
                <span className="tabular-nums">{pct}%</span>
            </div>
            <div className="mt-1.5 h-1.5 rounded-full bg-surface-muted">
                <div
                    className="h-1.5 rounded-full bg-accent transition-[width] duration-500 ease-out"
                    style={{ width: `${Math.max(pct, 3)}%` }}
                />
            </div>

            <dl className="mt-5 space-y-3">
                {FIELDS.map(({ key, label, required }) => {
                    const value = profile?.[key];
                    return (
                        <div key={key} className="flex items-start gap-3">
                            <span
                                className={cn(
                                    "mt-0.5 grid size-5 shrink-0 place-items-center rounded-full transition-colors duration-300",
                                    value
                                        ? "bg-success-soft text-success-ink"
                                        : "border border-line-strong",
                                )}
                            >
                                {value ? (
                                    <Check
                                        className="size-3"
                                        strokeWidth={3}
                                        aria-hidden
                                    />
                                ) : null}
                            </span>
                            <div className="min-w-0">
                                <dt className="text-xs text-muted">
                                    {label}
                                    {required && !value && (
                                        <span className="text-accent">
                                            {" "}
                                            · required
                                        </span>
                                    )}
                                </dt>
                                <dd
                                    key={String(value)}
                                    className={cn(
                                        "truncate text-sm",
                                        value
                                            ? "font-medium motion-safe:animate-[nd-fade_400ms_ease-out_both]"
                                            : "text-faint",
                                    )}
                                >
                                    {value ? String(value) : "Not yet"}
                                </dd>
                            </div>
                        </div>
                    );
                })}
            </dl>

            <div className="mt-5 border-t border-line pt-4">
                <p className="text-xs text-muted">Products</p>
                {profile?.items?.length ? (
                    <ul className="mt-2 flex flex-wrap gap-1.5">
                        {profile.items.map((item) => (
                            <li
                                key={item.name}
                                className="inline-flex items-center gap-1 rounded-lg bg-white/80 px-2 py-1 text-xs motion-safe:animate-[nd-fade_400ms_ease-out_both]"
                            >
                                {item.perishable && (
                                    <Leaf
                                        className="size-3 text-success-ink"
                                        aria-label="Perishable"
                                    />
                                )}
                                {item.name}
                                {item.unit && (
                                    <span className="text-faint">
                                        · {item.unit}
                                    </span>
                                )}
                            </li>
                        ))}
                    </ul>
                ) : (
                    <p className="mt-1 text-sm text-faint">Not yet</p>
                )}
            </div>

            {profile?.notes && (
                <div className="mt-4">
                    <p className="text-xs text-muted">Notes</p>
                    <p className="mt-1 text-sm text-ink-soft">
                        {profile.notes}
                    </p>
                </div>
            )}
        </div>
    );
}
