import { formatMoney, formatQty } from "@/lib/format";
import type { QuoteLine } from "@/lib/procurement";

export function QuoteTable({ lines }: { lines: QuoteLine[] }) {
    if (!lines.length)
        return <p className="text-xs text-muted">No quote yet.</p>;
    return (
        <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
                <thead className="text-faint">
                    <tr>
                        <th className="py-1.5 pr-3 font-medium">Asked for</th>
                        <th className="py-1.5 pr-3 font-medium">Product</th>
                        <th className="py-1.5 pr-3 text-right font-medium">
                            Qty
                        </th>
                        <th className="py-1.5 text-right font-medium">Price</th>
                    </tr>
                </thead>
                <tbody className="divide-y divide-line">
                    {lines.map((l) => (
                        <tr key={`${l.catalog_item_id}-${l.request_item}`}>
                            <td className="py-1.5 pr-3 text-ink-soft">
                                {l.request_item}
                            </td>
                            <td className="py-1.5 pr-3 text-ink">
                                {l.product}
                            </td>
                            <td className="py-1.5 pr-3 text-right tabular-nums">
                                {formatQty(l.quantity, l.unit)}
                            </td>
                            <td className="py-1.5 text-right tabular-nums">
                                {formatMoney(l.unit_price)}
                            </td>
                        </tr>
                    ))}
                </tbody>
            </table>
        </div>
    );
}
