// A small hover/focus tooltip, drawn in a portal so tables with overflow never clip it.
import { useEffect, useState, type ReactNode, type SyntheticEvent } from 'react'
import { createPortal } from 'react-dom'

interface Pos {
  x: number
  y: number
  below: boolean
}

interface Props {
  text: ReactNode
  children: ReactNode
  className?: string
  /** Make the trigger focusable so keyboard users get the tip too. */
  focusable?: boolean
  label?: string
}

const HALF_WIDTH = 170

export default function Tip({ text, children, className, focusable, label }: Props) {
  const [pos, setPos] = useState<Pos | null>(null)

  const show = (e: SyntheticEvent<HTMLElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    const x = Math.min(Math.max(r.left + r.width / 2, HALF_WIDTH + 8), window.innerWidth - HALF_WIDTH - 8)
    const below = r.top < 72
    setPos({ x, y: below ? r.bottom : r.top, below })
  }
  const hide = () => setPos(null)

  useEffect(() => {
    if (!pos) return
    window.addEventListener('scroll', hide, true)
    window.addEventListener('resize', hide)
    return () => {
      window.removeEventListener('scroll', hide, true)
      window.removeEventListener('resize', hide)
    }
  }, [pos])

  return (
    <span
      className={className}
      onMouseEnter={show}
      onMouseLeave={hide}
      onFocus={show}
      onBlur={hide}
      tabIndex={focusable ? 0 : undefined}
      aria-label={label}
    >
      {children}
      {pos &&
        createPortal(
          <div role="tooltip" className={`ev-tip${pos.below ? ' ev-tip-below' : ''}`} style={{ left: pos.x, top: pos.y }}>
            {text}
          </div>,
          document.body,
        )}
    </span>
  )
}
