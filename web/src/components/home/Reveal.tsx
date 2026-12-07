import { useEffect, useRef, type ReactNode } from 'react'

/**
 * Fades its content in the first time it scrolls into view. Children inside a `.home-stagger` list
 * follow one after another (set `--i` on each child). Respects prefers-reduced-motion (CSS and JS).
 * Only opacity and transform change, so nothing shifts the layout.
 */
export default function Reveal({ children, className }: { children: ReactNode; className?: string }) {
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    const show = () => el.setAttribute('data-visible', '')
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    if (reduce || typeof IntersectionObserver === 'undefined') {
      show()
      return
    }
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          show()
          io.disconnect()
        }
      },
      { rootMargin: '0px 0px -8% 0px', threshold: 0.08 },
    )
    io.observe(el)
    return () => io.disconnect()
  }, [])

  return (
    <div ref={ref} className={className ? `home-reveal ${className}` : 'home-reveal'}>
      {children}
    </div>
  )
}
