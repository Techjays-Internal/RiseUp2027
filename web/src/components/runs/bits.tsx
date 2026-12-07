// Small shared pieces for the Runs page: verdict and mode pills, a problem card and error helpers.

import type { ReactNode } from 'react'
import { ApiError } from '../../api'
import type { Mode, Verdict } from '../../types'
import { modeLabel, verdictView, type RunState } from './format'

export function toApiError(err: unknown): ApiError {
  return err instanceof ApiError ? err : new ApiError(0, err instanceof Error ? err.message : String(err))
}

export function VerdictTag({ verdict, status }: { verdict: Verdict | null | undefined; status?: RunState }) {
  const v = verdictView(verdict, status)
  return (
    <span className={`tag ${v.tag} runs-verdict`}>
      {v.running ? <span className="runs-pulse" aria-hidden /> : null}
      {v.label}
    </span>
  )
}

export function ModeTag({ mode }: { mode: Mode | string | null | undefined }) {
  return <span className="tag tag-neutral runs-mode">{modeLabel(mode)}</span>
}

export function ProblemCard({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="card runs-problem" role="alert">
      <h2 className="h3">{title}</h2>
      {children ? <div className="runs-problem-text">{children}</div> : null}
      {action ? <div className="cluster">{action}</div> : null}
    </div>
  )
}

/** A short, friendly explanation of an API failure. */
export function friendlyError(err: ApiError): string {
  if (err.status === 0) return 'Cannot reach the Luna server. Check that it is running on port 8000, then try again.'
  if (err.status >= 500) return `The server hit a problem (${err.status}): ${err.message}`
  return err.message
}
