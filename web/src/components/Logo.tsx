// Luna logo: a crescent moon (blue disc with an offset disc masked out) beside the "LUNA" wordmark.
import { useId } from 'react'

export default function Logo({ size = 22, wordmark = true }: { size?: number; wordmark?: boolean }) {
  // useId output can contain characters that break url(#…) references; keep it to [A-Za-z0-9_-].
  const maskId = `luna-crescent-${useId().replace(/[^A-Za-z0-9_-]/g, '')}`
  return (
    <span
      className="logo"
      role="img"
      aria-label="Luna"
      style={{ gap: Math.round(size * 0.42) }}
    >
      <svg className="logo-mark" width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" focusable="false">
        <defs>
          <mask id={maskId} maskUnits="userSpaceOnUse" x="0" y="0" width="24" height="24">
            <rect width="24" height="24" fill="white" />
            <circle cx="16.5" cy="8.5" r="8.5" fill="black" />
          </mask>
        </defs>
        <circle cx="12" cy="12" r="10" fill="var(--luna-blue, #2BA3F5)" mask={`url(#${maskId})`} />
      </svg>
      {wordmark && (
        <span className="logo-word" aria-hidden="true" style={{ fontSize: Math.round((size / 1.1) * 10) / 10 }}>
          LUNA
        </span>
      )}
    </span>
  )
}
