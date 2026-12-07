import type { ReactNode } from "react";

export interface Column {
  label: ReactNode;
  align?: "left" | "right";
  /** Visually hidden header (e.g. an actions column). */
  srOnly?: boolean;
}

export const cell = "px-3 py-2";
export const numCell = "px-3 py-2 text-right tabular-nums text-slate-700";

/** The dashboard's table frame: labelled, scrollable, consistent header styling. */
export function DataTable({
  label,
  columns,
  children,
  footer,
}: {
  label: string;
  columns: Column[];
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
      <table className="min-w-full text-sm" aria-label={label}>
        <thead className="bg-slate-50 text-left text-xs font-medium uppercase tracking-wide text-slate-500">
          <tr>
            {columns.map((c, i) => (
              <th
                key={i}
                scope="col"
                className={`${cell} ${c.align === "right" ? "text-right" : ""}`}
              >
                {c.srOnly ? <span className="sr-only">{c.label}</span> : c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">{children}</tbody>
        {footer && <tfoot className="border-t border-slate-200 bg-slate-50">{footer}</tfoot>}
      </table>
    </div>
  );
}

export function PageTitle({ children, aside }: { children: ReactNode; aside?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <h1 id="page-title" className="text-2xl font-semibold tracking-tight">
        {children}
      </h1>
      {aside}
    </div>
  );
}
