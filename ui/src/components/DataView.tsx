import type { CaseDetail, Invoice } from "../types";
import { inr } from "../format";

function InvoiceTable({ title, subtitle, rows }: { title: string; subtitle: string; rows: Invoice[] }) {
  const total = rows.reduce((a, r) => a + r.itc, 0);
  return (
    <section className="card">
      <div className="card-title row-between">
        <span>{title}</span>
        <span className="muted small">
          {rows.length} invoices · ITC {inr(total)}
        </span>
      </div>
      <div className="muted small" style={{ marginBottom: 8 }}>
        {subtitle}
      </div>
      <div className="table-wrap">
        <table className="rows compact">
          <thead>
            <tr>
              <th>Row</th>
              <th>Supplier</th>
              <th>GSTIN</th>
              <th>Invoice</th>
              <th>Date</th>
              <th className="num">Taxable</th>
              <th className="num">Rate</th>
              <th className="num">ITC</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td className="mono">{r.id}</td>
                <td>{r.supplier_name}</td>
                <td className="mono tiny">{r.gstin}</td>
                <td className="mono">{r.invoice_no}</td>
                <td>{r.invoice_date}</td>
                <td className="num">{inr(r.taxable_value)}</td>
                <td className="num">{r.gst_rate}%</td>
                <td className="num">{inr(r.itc)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default function DataView({ detail }: { detail: CaseDetail }) {
  return (
    <div className="stack">
      <div className="callout">
        This is everything the agent starts with: our purchase register and the government's GSTR-2B lists. All of it is
        synthetic. The mistakes were planted on purpose, and an answer key (hidden from the agent) is used to grade the run.
      </div>
      <InvoiceTable title="Our books (purchase register)" subtitle="Exported from the accounting software: what the client recorded as bought." rows={detail.books} />
      <InvoiceTable title={`GSTR-2B for ${detail.period}`} subtitle="From the GST portal: invoices the suppliers reported. ITC can only be claimed on these." rows={detail.gstr2b} />
      <InvoiceTable title="Next month's GSTR-2B" subtitle="Used to catch suppliers who filed late. Also contains next month's own invoices, which must not be paired." rows={detail.gstr2b_next} />
    </div>
  );
}
