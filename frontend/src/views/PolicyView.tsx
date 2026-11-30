import { useEffect, useState } from "react";
import { BookOpen, ExternalLink, Scale } from "lucide-react";
import { api, type Policy } from "../api";
import { Card, cx, Mono, SectionTitle, StatusBadge } from "../components/ui";

const RULES: [string, string, "ready_to_submit" | "needs_more_info" | "route_to_clinician" | "no_auth_required"][] = [
  ["Insurer doesn't require auth for the CPT", "stop after check_auth", "no_auth_required"],
  ["C5 not met (recent MRI/CT, no justification)", "+ imaging_justification", "route_to_clinician"],
  ["C3 not met after documented therapy (symptoms improved)", "clinical judgement needed", "route_to_clinician"],
  ["C1 / C2 / C3 / C5 not met or insufficient", "+ that criterion's missing item", "needs_more_info"],
  ["C4 met (red flag)", "C2 and C3 become not applicable", "ready_to_submit"],
  ["Everything met or not applicable", "", "ready_to_submit"],
];

export function PolicyView() {
  const [policy, setPolicy] = useState<Policy | null>(null);
  useEffect(() => { api.policy().then(setPolicy); }, []);
  if (!policy) return null;
  const insurers = Object.entries(policy.insurers);
  return (
    <div>
      <div className="mx-auto max-w-[1300px] space-y-5 p-6">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold text-slate-900"><BookOpen className="h-5 w-5 text-teal-600" /> {policy.service_name}: criteria</h1>
          <p className="mt-1 text-[13px] text-slate-500">
            From <Mono className="rounded bg-slate-100 px-1">policy/lumbar_mri.yaml</Mono>. Our own paraphrase, checked against the{" "}
            <a className="inline-flex items-center gap-0.5 text-teal-700 hover:underline" href="https://acsearch.acr.org/docs/69483/Narrative" target="_blank" rel="noreferrer">
              ACR Appropriateness Criteria® Low Back Pain <ExternalLink className="h-3 w-3" /></a>. Both insurers are fictional.
          </p>
        </div>
        <div className="grid gap-4 lg:grid-cols-2">
          {insurers.map(([key, ins]) => (
            <Card key={key} testId={`policy-${key}`}>
              <SectionTitle right={<Mono className="text-slate-400">{key}</Mono>}>{ins.name}</SectionTitle>
              <div className="grid grid-cols-3 gap-px border-y border-slate-100 bg-slate-100 text-center">
                {[["Conservative therapy", `${ins.conservative_therapy_weeks} wks`], ["Therapy window", `${ins.therapy_window_months} mo`], ["Imaging lookback", `${ins.imaging_lookback_months} mo`]].map(([k, v]) => (
                  <div key={k} className="bg-white py-2.5"><div className="text-[17px] font-semibold text-slate-900">{v}</div><div className="text-[11px] text-slate-400">{k}</div></div>
                ))}
              </div>
              <div className="px-4 py-2.5 text-[12px] text-slate-500">
                Prior auth required for:{" "}
                {Object.keys(policy.procedures).map((cpt) => (
                  <span key={cpt} className={cx("mr-1.5 inline-block rounded px-1.5 py-px font-mono text-[11px]",
                    ins.auth_required_cpt.includes(cpt) ? "bg-teal-50 text-teal-700" : "bg-slate-100 text-slate-400 line-through")}>{cpt}</span>
                ))}
              </div>
              <ul className="divide-y divide-slate-100 border-t border-slate-100">
                {policy.criteria_by_insurer[key].map((c) => (
                  <li key={c.id} className="flex gap-3 px-4 py-3">
                    <div className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-slate-100 font-mono text-[11px] font-semibold text-slate-600">{c.id}</div>
                    <div>
                      <div className="text-[13px] font-semibold text-slate-800">{c.title}</div>
                      <div className="text-[12.5px] leading-relaxed text-slate-600">{c.text}</div>
                      <div className="mt-0.5 text-[11px] text-slate-400">Evidence: {c.evidence_hint}</div>
                    </div>
                  </li>
                ))}
              </ul>
            </Card>
          ))}
        </div>
        <Card>
          <SectionTitle icon={Scale}>Status rules in <Mono>set_status</Mono>: code, not the model (first match wins)</SectionTitle>
          <table className="w-full text-[12.5px]">
            <tbody className="divide-y divide-slate-100">
              {RULES.map(([when, effect, status]) => (
                <tr key={when}>
                  <td className="px-4 py-2.5 text-slate-700">{when}</td>
                  <td className="px-4 py-2.5 text-slate-500">{effect}</td>
                  <td className="px-4 py-2.5 text-right"><StatusBadge status={status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="border-t border-slate-100 px-4 py-2.5 text-[12px] text-slate-500">
            A "met" without a valid citation is downgraded to insufficient_evidence. A C2 "met" whose cited count_weeks span is below the insurer minimum is changed to not_met. If the evidence step hits the step limit, a ready result becomes route_to_clinician. The four statuses are the only ones the schema allows: there is no approve or deny.
          </div>
        </Card>
      </div>
    </div>
  );
}
