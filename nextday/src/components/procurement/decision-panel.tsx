import { Card } from "@/components/ui/card";
import { formatMoney, formatQty } from "@/lib/format";
import type { Decision } from "@/lib/procurement";

function Stat({
    label,
    value,
    hint,
}: {
    label: string;
    value: string;
    hint?: string;
}) {
    return (
        <div className="rounded-2xl bg-white/80 px-4 py-3 shadow-sm">
            <p className="text-xs text-muted">{label}</p>
            <p className="mt-1 text-xl font-semibold tabular-nums text-ink">
                {value}
            </p>
            {hint ? <p className="text-xs text-success-ink">{hint}</p> : null}
        </div>
    );
}

export function DecisionPanel({ decision }: { decision: Decision }) {
    const pct =
        decision.baseline_total && decision.savings !== null
            ? `${((decision.savings / decision.baseline_total) * 100).toFixed(0)}% below the average quote`
            : undefined;
    return (
        <Card strong className="space-y-4 p-5">
            <h2 className="text-base font-semibold text-ink">Decision</h2>
            {decision.rationale ? (
                <p className="text-sm text-ink-soft">{decision.rationale}</p>
            ) : null}
            <div className="grid gap-3 sm:grid-cols-2">
                <Stat label="Total" value={formatMoney(decision.total)} />
                <Stat
                    label="Saved"
                    value={formatMoney(decision.savings)}
                    hint={pct}
                />
            </div>
            {decision.lines.length ? (
                <div className="overflow-x-auto">
                    <table className="w-full text-left text-sm">
                        <thead className="text-xs text-faint">
                            <tr>
                                <th className="py-2 pr-3 font-medium">Item</th>
                                <th className="py-2 pr-3 font-medium">
                                    Buy from
                                </th>
                                <th className="py-2 pr-3 text-right font-medium">
                                    Qty
                                </th>
                                <th className="py-2 pr-3 text-right font-medium">
                                    Price
                                </th>
                                <th className="py-2 font-medium">Others</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-line">
                            {decision.lines.map((l) => (
                                <tr key={`${l.item}-${l.catalog_item_id}`}>
                                    <td className="py-2 pr-3">
                                        <span className="block text-ink">
                                            {l.item}
                                        </span>
                                        <span className="block text-xs text-muted">
                                            {l.product}
                                        </span>
                                    </td>
                                    <td className="py-2 pr-3 text-ink-soft">
                                        {l.seller_name}
                                    </td>
                                    <td className="py-2 pr-3 text-right tabular-nums">
                                        {formatQty(l.quantity, l.unit)}
                                    </td>
                                    <td className="py-2 pr-3 text-right tabular-nums">
                                        {formatMoney(l.unit_price)}
                                    </td>
                                    <td className="py-2 text-xs text-muted">
                                        {l.alternatives.length
                                            ? l.alternatives
                                                  .map(
                                                      (a) =>
                                                          `${a.seller_name} ${formatMoney(a.unit_price)}`,
                                                  )
                                                  .join(", ")
                                            : "—"}
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            ) : null}
            {decision.unfilled.length ? (
                <div className="rounded-2xl border border-accent/30 bg-accent-soft px-4 py-3">
                    <p className="text-sm font-medium text-accent-ink">
                        Couldn't fully source
                    </p>
                    <ul className="mt-1 space-y-0.5 text-xs text-accent-ink">
                        {decision.unfilled.map((u) => (
                            <li key={u.item}>
                                {u.item}: {formatQty(u.quantity_missing)}{" "}
                                missing. {u.reason}
                            </li>
                        ))}
                    </ul>
                </div>
            ) : null}
        </Card>
    );
}
