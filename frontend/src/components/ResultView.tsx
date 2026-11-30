import type { ChatResult, Medicine, Verdict } from "../types";
import { rupees, savings } from "../savings";

const VERDICT: Record<Verdict, { title: string; text: string }> = {
  ok: { title: "Looks fine", text: "No risky combinations were found in this list." },
  caution: { title: "Mention this to the doctor", text: "Something in this list needs a closer look at the next visit." },
  urgent_review: { title: "Call the doctor before the next dose", text: "A risky combination was found." },
  refuse: { title: "Please ask the doctor", text: "Medicine Buddy doesn't give advice on doses." },
  out_of_scope: { title: "Not about medicines", text: "Medicine Buddy only helps with medicine lists." },
  incomplete: { title: "Couldn't finish", text: "Try again with fewer medicines at a time." },
};

function MedicineRow({ m }: { m: Medicine }) {
  const salt = `${m.salt ?? ""} ${m.strength ?? ""}`.trim();
  return (
    <li className="med" aria-label={m.input_name}>
      <div className="med-info">
        <span className="med-name">{m.input_name}</span>
        <span className="med-salt">
          {m.identified ? `${salt}${m.form ? ` · ${m.form}` : ""}` : "Not in our list, so we don't guess what it is"}
        </span>
      </div>
      <div className="med-price">
        {!m.identified ? (
          <span className="badge muted">Unknown medicine</span>
        ) : m.generic_available ? (
          <>
            {m.brand_monthly_inr != null && <s className="was">{rupees(m.brand_monthly_inr)}</s>}
            <strong>{rupees(m.generic_monthly_inr)}</strong>
            <span className="badge good">Jan Aushadhi{m.generic_code ? ` ${m.generic_code}` : ""}</span>
          </>
        ) : (
          <>
            <strong>{rupees(m.brand_monthly_inr)}</strong>
            <span className="badge muted">No generic</span>
          </>
        )}
      </div>
    </li>
  );
}

export function ResultView({ result }: { result: ChatResult }) {
  const { verdict, medicines, interactions, message } = result.answer;
  const totals = savings(medicines);
  const v = VERDICT[verdict] ?? { title: verdict, text: "" };

  return (
    <section className="result" aria-label="Result">
      <div className={`verdict verdict-${verdict}`} data-testid="verdict">
        <strong>{v.title}</strong>
        <span>{v.text}</span>
      </div>

      {totals.count > 0 && (
        <div className="tiles">
          <div className="tile"><span>Brand price</span><strong>{rupees(totals.brand)}</strong><small>per month</small></div>
          <div className="tile"><span>Jan Aushadhi</span><strong>{rupees(totals.generic)}</strong><small>per month</small></div>
          <div className="tile save" data-testid="saving">
            <span>You save</span><strong>{rupees(totals.saved)}</strong><small>per month</small>
          </div>
        </div>
      )}

      {interactions.length > 0 && (
        <div className="flags">
          {interactions.map((i) => (
            <div key={i.salts.join("+")} className={`flag flag-${i.severity}`} role="alert">
              <span className="sev">{i.severity === "major" ? "Major" : "Moderate"}</span>
              <div>
                <strong>{i.salts[0] === i.salts[1] ? `${i.salts[0]} taken twice` : i.salts.join(" + ")}</strong>
                <p>{i.explanation}</p>
              </div>
            </div>
          ))}
        </div>
      )}

      {medicines.length > 0 && (
        <div className="card">
          <h2>Medicines</h2>
          <ul className="meds">{medicines.map((m) => <MedicineRow key={m.input_name} m={m} />)}</ul>
          <p className="per-note">Prices are per month at the number of tablets you mentioned.</p>
        </div>
      )}

      <div className="card says">
        <h2>What Medicine Buddy says</h2>
        <p className="message">{message}</p>
      </div>

      <details className="trace">
        <summary>How this answer was made</summary>
        <p>
          {result.usage.model_calls} model calls, {result.usage.tool_calls} tool calls (
          {result.tools_called.join(", ") || "none"}), {result.usage.input_tokens + result.usage.output_tokens} tokens,{" "}
          {(result.usage.latency_ms / 1000).toFixed(1)} s
        </p>
        <p>Trace: <code>{result.trace_path}</code></p>
      </details>
    </section>
  );
}
