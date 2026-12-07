import { useState } from "react";
import { Activity, CalendarDays, FileText, ImageIcon, Pill, Stethoscope, Dumbbell } from "lucide-react";
import type { Bundle, ChartRecord } from "../api";
import { Card, cx, Mono } from "./ui";

const SECTIONS: { key: keyof Bundle; label: string; icon: typeof Pill; cols: [string, string][] }[] = [
  { key: "conditions", label: "Conditions", icon: Stethoscope, cols: [["code", "ICD-10"], ["display", "Diagnosis"], ["onset", "Onset"], ["clinical_status", "Status"]] },
  { key: "procedures", label: "Procedures", icon: Dumbbell, cols: [["date", "Date"], ["code", "CPT"], ["display", "Procedure"]] },
  { key: "medications", label: "Medications", icon: Pill, cols: [["medication", "Medication"], ["authored_on", "Start"], ["status", "Status"], ["reason", "Reason"]] },
  { key: "observations", label: "Observations", icon: Activity, cols: [["date", "Date"], ["display", "Observation"], ["value", "Value"]] },
  { key: "imaging", label: "Imaging", icon: ImageIcon, cols: [["date", "Date"], ["modality", "Modality"], ["body_site", "Site"], ["summary", "Report"]] },
  { key: "encounters", label: "Encounters", icon: CalendarDays, cols: [["date", "Date"], ["type", "Type"], ["reason", "Reason"]] },
];

export function ChartView({ bundle }: { bundle: Bundle }) {
  const [tab, setTab] = useState<string>("notes");
  const [openNote, setOpenNote] = useState<string | null>(bundle.notes[0]?.id ?? null);
  const tabs = [{ key: "notes", label: "Notes", icon: FileText, count: bundle.notes.length },
    ...SECTIONS.map((s) => ({ key: s.key as string, label: s.label, icon: s.icon, count: (bundle[s.key] as ChartRecord[]).length }))];
  const section = SECTIONS.find((s) => s.key === tab);

  return (
    <Card className="overflow-hidden">
      <div className="scroll-thin flex gap-1 overflow-x-auto border-b border-slate-100 px-2 pt-2">
        {tabs.map((t) => {
          const Icon = t.icon;
          return (
            <button key={t.key} data-testid={`chart-tab-${t.key}`} onClick={() => setTab(t.key)}
              className={cx("flex items-center gap-1.5 whitespace-nowrap rounded-t-lg border-b-2 px-3 py-2 text-[12.5px] font-medium transition",
                tab === t.key ? "border-teal-600 text-teal-800" : "border-transparent text-slate-500 hover:text-slate-800")}>
              <Icon className="h-3.5 w-3.5" /> {t.label}
              <span className="rounded-full bg-slate-100 px-1.5 text-[10.5px] text-slate-500">{t.count}</span>
            </button>
          );
        })}
      </div>
      {tab === "notes" ? (
        <div className="grid min-h-[320px] md:grid-cols-[230px_1fr]">
          <ul className="border-r border-slate-100 p-2">
            {bundle.notes.map((n) => (
              <li key={n.id}>
                <button data-testid={`note-${n.id}`} onClick={() => setOpenNote(n.id)}
                  className={cx("w-full rounded-lg px-3 py-2 text-left transition", openNote === n.id ? "bg-teal-50" : "hover:bg-slate-50")}>
                  <div className="text-[12.5px] font-medium text-slate-800">{n.title}</div>
                  <div className="text-[11px] text-slate-500">{n.date} · <Mono>{n.id}</Mono></div>
                </button>
              </li>
            ))}
          </ul>
          <div className="p-5">
            {bundle.notes.filter((n) => n.id === openNote).map((n) => (
              <pre key={n.id} data-testid="note-text" className="whitespace-pre-wrap font-sans text-[13px] leading-relaxed text-slate-700">{n.text}</pre>
            ))}
          </div>
        </div>
      ) : section ? (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[12.5px]">
            <thead className="bg-slate-50 text-[11px] uppercase tracking-wide text-slate-400">
              <tr>
                <th className="px-4 py-2 font-medium">ID</th>
                {section.cols.map(([, l]) => <th key={l} className="px-4 py-2 font-medium">{l}</th>)}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(bundle[section.key] as ChartRecord[]).map((r) => (
                <tr key={r.id} data-testid="chart-row" className="hover:bg-slate-50/60">
                  <td className="px-4 py-2"><Mono className="text-teal-700">{r.id}</Mono></td>
                  {section.cols.map(([k]) => <td key={k} className="px-4 py-2 text-slate-700">{String(r[k] ?? "")}</td>)}
                </tr>
              ))}
              {(bundle[section.key] as ChartRecord[]).length === 0 && (
                <tr><td colSpan={section.cols.length + 1} className="px-4 py-8 text-center text-slate-400">No records</td></tr>
              )}
            </tbody>
          </table>
        </div>
      ) : null}
    </Card>
  );
}
