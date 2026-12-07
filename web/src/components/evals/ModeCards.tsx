// One card per mode (graph, raw, oracle) showing that mode's latest result. Clicking a card opens that result.
import type { EvalMode, EvalSummary } from '../../types'
import { fmtPct, fmtSeconds, fmtSteps, fmtTime, fmtTokens, MODE_BLURB, MODE_LABEL, MODES, rateTone, summaryMode } from './format'
import { Meter } from './parts'

interface Props {
  items: EvalSummary[]
  selected: string | null
  onSelect: (name: string) => void
}

/** The newest result per mode (items arrive newest first). */
export function latestByMode(items: EvalSummary[]): Partial<Record<EvalMode, EvalSummary>> {
  const out: Partial<Record<EvalMode, EvalSummary>> = {}
  for (const s of items) {
    const m = summaryMode(s)
    if (m && !out[m]) out[m] = s
  }
  return out
}

export default function ModeCards({ items, selected, onSelect }: Props) {
  const latest = latestByMode(items)
  return (
    <div className="ev-modes">
      {MODES.map((mode) => {
        const s = latest[mode]
        if (!s) {
          return (
            <div key={mode} className="card-soft ev-mode ev-mode-empty">
              <div className="ev-mode-head">
                <span className="h3">{MODE_LABEL[mode]}</span>
                <span className="eyebrow">{MODE_BLURB[mode]}</span>
              </div>
              <p className="muted">
                No {MODE_LABEL[mode].toLowerCase()} run yet. Run <code className="mono">--mode {mode}</code> to add one.
              </p>
            </div>
          )
        }
        const tone = rateTone(s.pass_rate)
        const tokens = (s.total_input_tokens ?? 0) + (s.total_output_tokens ?? 0)
        const isSel = selected === s.name
        return (
          <button
            key={mode}
            type="button"
            className={`card ev-mode${isSel ? ' is-selected' : ''}`}
            onClick={() => onSelect(s.name)}
            aria-pressed={isSel}
            title={`Show the case table for ${s.name}`}
          >
            <div className="ev-mode-head">
              <span className="h3">{MODE_LABEL[mode]}</span>
              <span className="eyebrow">{latestLabel(mode)}</span>
            </div>
            <div className="ev-mode-score">
              <span className="ev-big">
                {s.pass ?? '—'}
                <span className="ev-big-total">/{s.total ?? '—'}</span>
              </span>
              <span className={`tag tag-${tone}`}>{fmtPct(s.pass_rate)}</span>
            </div>
            <Meter rate={s.pass_rate} tone={tone} />
            <dl className="ev-stats">
              <div>
                <dt>Mean steps</dt>
                <dd>{fmtSteps(s.mean_steps)}</dd>
              </div>
              <div>
                <dt>Mean latency</dt>
                <dd>{fmtSeconds(s.mean_latency_s)}</dd>
              </div>
              <div>
                <dt>Total tokens</dt>
                <dd title={`${(s.total_input_tokens ?? 0).toLocaleString('en-US')} in · ${(s.total_output_tokens ?? 0).toLocaleString('en-US')} out`}>
                  {fmtTokens(tokens)}
                </dd>
              </div>
            </dl>
            <div className="ev-mode-foot">
              <span className="muted">{fmtTime(s.created ?? s.name)}</span>
              {mode === 'oracle' && <span className="tag tag-info">harness self-test, no model</span>}
            </div>
          </button>
        )
      })}
    </div>
  )
}

function latestLabel(mode: EvalMode): string {
  return mode === 'oracle' ? 'Solver in place of the agent' : `Latest live run · ${MODE_BLURB[mode].toLowerCase()}`
}
