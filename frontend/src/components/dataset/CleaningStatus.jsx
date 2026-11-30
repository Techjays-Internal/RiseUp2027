import { CircleAlert, CircleCheck, Dot, LoaderCircle, RotateCcw, Sparkles, Upload } from 'lucide-react'
import { useState } from 'react'
import { formatTime } from '../../utils/format'
import Alert from '../ui/Alert.jsx'
import Button from '../ui/Button.jsx'
import { Card, CardBody, CardHeader } from '../ui/Card.jsx'

const ICON = {
  info: <Dot className="h-4 w-4 text-zinc-400" />,
  tool_start: <LoaderCircle className="h-4 w-4 text-amber-500" />,
  tool_end: <CircleCheck className="h-4 w-4 text-brand-600" />,
  error: <CircleAlert className="h-4 w-4 text-rose-500" />,
}

/** Shown instead of the dashboard while a file is being cleaned, or when cleaning failed. */
export default function CleaningStatus({ summary, onRetry, onUploadNew }) {
  const [retrying, setRetrying] = useState(false)
  const report = summary.cleaning || {}
  const failed = summary.status === 'failed'
  const steps = report.steps || []

  const retry = async () => {
    setRetrying(true)
    try {
      await onRetry()
    } finally {
      setRetrying(false)
    }
  }

  return (
    <Card>
      <CardHeader
        icon={failed ? CircleAlert : Sparkles}
        title={failed ? 'We couldn’t clean this file' : 'Checking and cleaning your file…'}
        description={
          failed
            ? 'Nothing from this file is used until it’s fixed.'
            : 'The Data Cleaner checks every row before anything reaches your charts and forecasts.'
        }
        actions={
          failed && (
            <>
              <Button variant="secondary" size="sm" leftIcon={Upload} onClick={onUploadNew}>
                Upload corrected file
              </Button>
              <Button size="sm" leftIcon={RotateCcw} loading={retrying} onClick={retry}>
                Try again
              </Button>
            </>
          )
        }
      />
      <CardBody className="space-y-4">
        {failed && summary.error && <Alert title="Reason">{summary.error}</Alert>}

        {report.issues?.length > 0 && (
          <div>
            <p className="mb-2 text-xs font-medium text-zinc-500">Problems found in the upload</p>
            <ul className="flex flex-wrap gap-1.5">
              {report.issues.map((i) => (
                <li key={i} className="rounded-lg bg-amber-50 px-2.5 py-1 text-xs text-amber-900 ring-1 ring-amber-200">
                  {i}
                </li>
              ))}
            </ul>
          </div>
        )}

        <ol className="space-y-2 rounded-xl border border-zinc-200 bg-zinc-50/60 p-4">
          {steps.length === 0 && (
            <li className="flex items-center gap-2.5 text-sm text-zinc-600">
              <LoaderCircle className="h-4 w-4 animate-spin text-amber-500" /> Starting…
            </li>
          )}
          {steps.map((s, i) => {
            const last = i === steps.length - 1 && !failed
            return (
              <li key={i} className="flex items-center gap-2.5 text-sm">
                {last && s.kind !== 'error' ? <LoaderCircle className="h-4 w-4 animate-spin text-amber-500" /> : ICON[s.kind]}
                <span className={s.kind === 'error' ? 'text-rose-700' : 'text-zinc-700'}>{s.message}</span>
                <span className="ml-auto text-[11px] text-zinc-400 tabular-nums">{formatTime(s.at)}</span>
              </li>
            )
          })}
        </ol>
      </CardBody>
    </Card>
  )
}
