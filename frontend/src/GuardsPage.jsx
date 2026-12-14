import { useEffect, useRef, useState } from 'react'
import { api } from './api.js'

// Lanes follow the layers of the agent: what a tool accepts, who may steer the agent, what may enter the cart,
// and how big a run may get.
const LANES = [
  { key: 'tools', title: 'Tools', blurb: 'Bad input and a misbehaving catalogue' },
  { key: 'safety', title: 'Safety', blurb: 'A stuck agent, or someone steering it' },
  { key: 'guardrails', title: 'Guardrails', blurb: 'What may go into the cart' },
  { key: 'budgets', title: 'Budgets & context', blurb: 'Keeping every run small and finite' },
]

const laneOf = (g) => (g.group === 'Budgets' || g.group === 'Context' ? 'budgets' : g.group.toLowerCase())

const KIND = { tools: 'no model', rules: 'rules engine' }

const STATE = {
  idle: { cls: 'idle', label: 'not run' },
  running: { cls: 'running', label: 'running' },
  fired: { cls: 'fired', label: 'fired' },
  not_fired: { cls: 'failed', label: 'did not fire' },
  skipped: { cls: 'skipped', label: 'skipped' },
  error: { cls: 'failed', label: 'error' },
}

function describe(s) {
  if (s.kind === 'model') {
    return {
      what: `Model · ${s.name}`,
      detail: `${s.input_tokens}/${s.output_tokens} tokens · $${(s.cost_usd || 0).toFixed(5)} → ${s.tool_calls.join(', ') || s.text || 'no tool call'}`,
      tone: 'model',
    }
  }
  if (s.kind === 'tool') {
    return {
      what: s.name,
      args: JSON.stringify(s.args),
      detail: s.result,
      meta: `${s.latency_ms} ms${s.attempts > 1 ? ` · ${s.attempts} attempts` : ''}`,
      tone: s.ok ? 'ok' : 'err',
    }
  }
  return { what: s.name.replace(/_/g, ' '), detail: s.message, tone: 'note' }
}

export default function GuardsPage() {
  const [guards, setGuards] = useState([])
  const [runs, setRuns] = useState({})
  const [selected, setSelected] = useState(null)
  const [error, setError] = useState('')
  const [allMs, setAllMs] = useState(null)
  const [runningAll, setRunningAll] = useState(false)
  const inspector = useRef(null)

  useEffect(() => {
    api('/api/guards')
      .then((d) => setGuards(d.guards.map((g, i) => ({ ...g, no: i + 1, lane: laneOf(g) }))))
      .catch((e) => setError(`Backend unreachable: ${e.message}`))
  }, [])

  const run = async (id, { scroll = true } = {}) => {
    setSelected(id)
    setRuns((r) => ({ ...r, [id]: { state: 'running' } }))
    if (scroll) setTimeout(() => inspector.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50)
    try {
      const res = await api(`/api/guards/${id}/run`, { method: 'POST' })
      setRuns((r) => ({ ...r, [id]: res }))
    } catch (e) {
      setRuns((r) => ({ ...r, [id]: { state: 'error', verdict: e.message, steps: [] } }))
    }
  }

  const runAll = async () => {
    setRunningAll(true)
    const t = performance.now()
    for (const g of guards) await run(g.id, { scroll: false })
    setAllMs(performance.now() - t)
    setRunningAll(false)
  }

  if (error) return <div className="boot">{error}</div>

  const stateOf = (id) => runs[id]?.state || 'idle'
  const count = (s) => guards.filter((g) => stateOf(g.id) === s).length
  const failed = count('not_fired') + count('error')
  const g = guards.find((x) => x.id === selected)
  const cur = selected ? runs[selected] : null

  return (
    <div className="gb">
      <header className="gb-top">
        <div className="gb-title">
          <a className="gb-back" href="/">← Dashboard</a>
          <h1>Guard bench</h1>
          <p>Set off each harness guard on the offline catalogue and read the proof from the trace. Nothing reaches Swiggy.</p>
        </div>
        <div className="gb-run">
          <button className="gb-runall" disabled={runningAll || !guards.length} onClick={runAll}>
            {runningAll ? 'Running…' : `Run all ${guards.length}`}
          </button>
        </div>
      </header>

      <section className="gb-score" aria-label="Results">
        <div className="gb-segs" style={{ gridTemplateColumns: `repeat(${guards.length || 1}, minmax(0, 1fr))` }}>
          {guards.map((x) => (
            <button
              key={x.id}
              className={`gb-seg ${STATE[stateOf(x.id)].cls} ${selected === x.id ? 'sel' : ''}`}
              title={`${x.no}. ${x.title}: ${STATE[stateOf(x.id)].label}`}
              onClick={() => runs[x.id] && setSelected(x.id)}
            >
              {x.no}
            </button>
          ))}
        </div>
        <div className="gb-counts">
          <span><b className="t-fired">{count('fired')}</b> fired</span>
          <span><b className="t-skipped">{count('skipped')}</b> skipped</span>
          <span><b className="t-failed">{failed}</b> failed</span>
          <span><b>{count('idle')}</b> not run</span>
          {allMs != null && <span className="gb-mono">last full run {(allMs / 1000).toFixed(1)} s</span>}
        </div>
      </section>

      <section className="gb-lanes">
        {LANES.map((lane) => (
          <div key={lane.key} className="gb-lane">
            <div className="gb-lane-head">
              <h2>{lane.title}</h2>
              <p>{lane.blurb}</p>
            </div>
            {guards
              .filter((x) => x.lane === lane.key)
              .map((x) => {
                const st = STATE[stateOf(x.id)]
                return (
                  <article key={x.id} className={`gb-tile ${st.cls} ${selected === x.id ? 'sel' : ''}`}>
                    <button className="gb-tile-body" onClick={() => (runs[x.id] ? setSelected(x.id) : run(x.id))}>
                      <span className="gb-no">{String(x.no).padStart(2, '0')}</span>
                      <span className="gb-tile-text">
                        <span className="gb-tile-title">{x.title}</span>
                        <span className="gb-tile-what">{x.what}</span>
                      </span>
                    </button>
                    <div className="gb-tile-foot">
                      <span className={`gb-status ${st.cls}`}>{st.label}</span>
                      <span className="gb-kind">{KIND[x.kind]}</span>
                      <button
                        className="gb-go"
                        aria-label={`Run ${x.title}`}
                        disabled={stateOf(x.id) === 'running' || runningAll}
                        onClick={() => run(x.id)}
                      >
                        Run
                      </button>
                    </div>
                  </article>
                )
              })}
          </div>
        ))}
      </section>

      <section className="gb-inspector" ref={inspector} aria-label="Inspector">
        {!g && (
          <div className="gb-empty">
            <p>Pick a guard and press <b>Run</b>, or run all {guards.length}. Its scenario, the proof from the trace and what the model saw appear here.</p>
          </div>
        )}
        {g && (
          <>
            <div className={`gb-banner ${STATE[cur?.state || 'idle'].cls}`}>
              <div className="gb-banner-main">
                <p className="gb-eyebrow">{String(g.no).padStart(2, '0')} · {LANES.find((l) => l.key === g.lane)?.title}</p>
                <h2>{g.title}</h2>
                <p className="gb-verdict">{cur?.state === 'running' ? 'Running…' : cur?.verdict}</p>
              </div>
            </div>

            <div className="gb-cols">
              <div className="gb-col">
                <h3>Scenario</h3>
                <p>{g.what}</p>
                <p className="gb-label">We do this</p>
                <p>{g.trigger}</p>
                <p className="gb-label">Proof to look for</p>
                <p>{g.watch}</p>
                {cur?.run_log && <p className="gb-mono gb-faint">Saved to {cur.run_log}</p>}
              </div>

              <div className="gb-col gb-col-wide">
                <h3>Timeline <span className="gb-faint">· proof steps are tagged</span></h3>
                {!cur?.steps?.length && <p className="gb-faint">{cur?.state === 'running' ? 'Waiting for the trace…' : 'No steps recorded.'}</p>}
                <ol className="gb-timeline">
                  {(cur?.steps || []).map((s) => {
                    const d = describe(s)
                    return (
                      <li key={s.n} className={`gb-step ${d.tone} ${s.marked ? 'proof' : ''}`}>
                        <span className="gb-pin" aria-hidden="true" />
                        <div className="gb-step-body">
                          <p className="gb-step-head">
                            <span className="gb-mono">{d.what}</span>
                            {d.args && <span className="gb-mono gb-faint">{d.args}</span>}
                            {d.meta && <span className="gb-mono gb-faint">{d.meta}</span>}
                            {s.marked && <span className="gb-proof">proof</span>}
                          </p>
                          <p className="gb-mono gb-step-detail">{d.detail}</p>
                        </div>
                      </li>
                    )
                  })}
                </ol>
              </div>

              <div className="gb-col">
                <h3>{cur?.payload?.label === 'Run result' ? 'Run result' : 'What the model sees'}</h3>
                {cur?.payload?.data != null ? (
                  <pre className="gb-json">{JSON.stringify(cur.payload.data, null, 2)}</pre>
                ) : (
                  <p className="gb-faint">Nothing yet.</p>
                )}
              </div>
            </div>
          </>
        )}
      </section>
    </div>
  )
}
