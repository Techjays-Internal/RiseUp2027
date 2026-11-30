import { useHealth } from '../../hooks/useHealth'
import { cn } from '../../utils/cn'

function Pill({ ok, warn, label, title }) {
  return (
    <span
      title={title}
      className="inline-flex items-center gap-1.5 rounded-full bg-zinc-100 px-2.5 py-1 text-[11px] font-medium text-zinc-600"
    >
      <span className={cn('h-1.5 w-1.5 rounded-full', ok ? 'bg-brand-500' : warn ? 'bg-amber-500' : 'bg-rose-500')} />
      {label}
    </span>
  )
}

/** Small health indicators for the services the agents depend on. */
export default function ServiceStatus() {
  const { health, reachable } = useHealth()
  if (!reachable) return <Pill ok={false} label="Backend offline" />
  if (!health) return null

  const tf = health.timesfm
  return (
    <div className="hidden items-center gap-1.5 md:flex">
      <Pill ok={health.llm} label="AI" title={`LLM via SubAPI (${health.llm_model})`} />
      {health.forecaster === 'timesfm' && (
        <Pill ok={tf === 'ready'} warn={tf === 'loading'} label={tf === 'ready' ? 'TimesFM' : `TimesFM ${tf}`} title="Forecasting service" />
      )}
      <Pill
        ok={health.sandbox === 'ready'}
        warn={health.sandbox === 'missing_image'}
        label="Sandbox"
        title={health.sandbox === 'ready' ? 'Python sandbox ready' : `Python sandbox: ${health.sandbox}`}
      />
      <Pill ok={health.mongo} label="DB" title="MongoDB" />
    </div>
  )
}
