// DOM overlays drawn on top of the 3D canvas: toolbar, legend, scale hint, details card, measurements, empty state.
import { useEffect, useRef, useState } from 'react'
import type { CSSProperties, MouseEvent as ReactMouseEvent, ReactNode } from 'react'
import type { Element } from '../../types'
import type { Measurement, ViewMode, ViewPreset } from './model'
import { KIND_LABEL, SYSTEM_LABEL, VIEW_MODES, VIEW_PRESETS, sizeOf, zRangeText } from './model'

// ---------------------------------------------------------------- icons (16px, 1.5px stroke, currentColor)

function Icon({ children }: { children: ReactNode }) {
  return (
    <svg
      className="lv-icon"
      width="16"
      height="16"
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  )
}

const IconPerspective = () => (
  <Icon>
    <path d="M2.5 4.5 13.5 2v12l-11-2.5z" />
    <path d="M2.5 8h11" opacity=".55" />
  </Icon>
)
const IconOrtho = () => (
  <Icon>
    <rect x="2.5" y="2.5" width="11" height="11" rx="1" />
    <path d="M2.5 8h11" opacity=".55" />
  </Icon>
)
const IconFitAll = () => (
  <Icon>
    <path d="M2.5 6V2.5H6M10 2.5h3.5V6M13.5 10v3.5H10M6 13.5H2.5V10" />
    <rect x="5.5" y="5.5" width="5" height="5" rx=".75" />
  </Icon>
)
const IconTarget = () => (
  <Icon>
    <circle cx="8" cy="8" r="5" />
    <circle cx="8" cy="8" r="1.5" />
    <path d="M8 1v2M8 13v2M1 8h2M13 8h2" />
  </Icon>
)
const IconHome = () => (
  <Icon>
    <path d="M2.5 7.5 8 3l5.5 4.5" />
    <path d="M4 6.5v7h8v-7" />
    <path d="M6.75 13.5V10h2.5v3.5" />
  </Icon>
)
const IconLabels = () => (
  <Icon>
    <path d="M2.5 3.5v4.1l5.9 5.9a1 1 0 0 0 1.4 0l3.7-3.7a1 1 0 0 0 0-1.4L7.6 2.5H3.5a1 1 0 0 0-1 1z" />
    <circle cx="5.25" cy="5.25" r=".9" />
  </Icon>
)
const IconSection = () => (
  <Icon>
    <path d="M3 5.5 8 3l5 2.5v5L8 13l-5-2.5z" />
    <path d="M1.5 8h13" strokeDasharray="1.6 1.6" />
  </Icon>
)
const IconMeasure = () => (
  <Icon>
    <rect x="1.75" y="5.25" width="12.5" height="5.5" rx="1" transform="rotate(-30 8 8)" />
    <path d="m5 9.9-.9-1.6M7.3 8.6l-.9-1.6M9.6 7.3l-.9-1.6M11.9 6l-.9-1.6" />
  </Icon>
)
const IconCamera = () => (
  <Icon>
    <path d="M2.5 5.5a1 1 0 0 1 1-1h1.8l1.2-1.5h3l1.2 1.5h1.8a1 1 0 0 1 1 1v6.5a1 1 0 0 1-1 1h-9a1 1 0 0 1-1-1z" />
    <circle cx="8" cy="8.5" r="2.25" />
  </Icon>
)
const IconRealistic = () => (
  <Icon>
    <path d="M2 4.5h12M2 11.5h12" />
    <path d="M7.25 4.5v7M8.75 4.5v7" />
  </Icon>
)
const IconBoxes = () => (
  <Icon>
    <rect x="2.5" y="5" width="11" height="6" rx=".75" />
  </Icon>
)
const IconBuilding = () => (
  <Icon>
    <path d="M2.5 13.5h11" />
    <path d="M3.5 13.5V3.5l5-1.5v11.5" />
    <path d="M8.5 6h4v7.5" />
    <path d="M5.5 5.5h1M5.5 8h1M5.5 10.5h1M10.25 8.5h.5M10.25 11h.5" />
  </Icon>
)
const IconChevron = () => (
  <svg className="lv-chev" width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor"
    strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="m3 4.5 3 3 3-3" />
  </svg>
)
const IconClose = () => (
  <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5"
    strokeLinecap="round" aria-hidden="true">
    <path d="m3.5 3.5 7 7M10.5 3.5l-7 7" />
  </svg>
)

// ---------------------------------------------------------------- toolbar

/** Keep keyboard focus on the viewer when a toolbar button is clicked with the mouse (shortcuts keep working). */
function keepFocus(e: ReactMouseEvent) {
  e.preventDefault()
}

interface ToolButtonProps {
  tip: string
  k?: string
  pressed?: boolean
  disabled?: boolean
  onClick(): void
  icon: ReactNode
  text?: string
}

function ToolButton({ tip, k, pressed, disabled, onClick, icon, text }: ToolButtonProps) {
  return (
    <button
      type="button"
      className={`lv-tb-btn lv-tool${text ? ' has-text' : ''}`}
      data-tip={tip}
      data-key={k}
      aria-label={k ? `${tip} (${k})` : tip}
      aria-pressed={pressed}
      disabled={disabled}
      onMouseDown={keepFocus}
      onClick={onClick}
    >
      {icon}
      {text && <span className="lv-tool-text">{text}</span>}
    </button>
  )
}

export interface ToolbarProps {
  view: ViewPreset | null
  onView(v: ViewPreset): void
  ortho: boolean
  onToggleOrtho(): void
  onFitAll(): void
  onHome(): void
  onFrameFocus(): void
  /** e.g. 'Go to clash C1' or 'Frame D1'; null = nothing to frame (button disabled) */
  focusLabel: string | null
  mode: ViewMode
  onMode(m: ViewMode): void
  /** false when there is no clash and no selection: Context and Isolate are disabled with a hint */
  hasFocus: boolean
  labels: boolean
  onToggleLabels(): void
  /** Realistic building parts (true) or simple boxes (false). */
  realistic: boolean
  /** True when the scene is too busy for the realistic look (simple boxes are forced). */
  realisticBlocked: boolean
  onToggleRealistic(): void
  ceiling: boolean
  onToggleCeiling(): void
  /** Whole building (true) or the ceiling void (false). */
  building: boolean
  onToggleBuilding(): void
  /** Whole building: services and structure only. */
  mepOnly: boolean
  onToggleMep(): void
  /** Whole building: show the floors above the current storey (else they are ghosted). */
  showAbove: boolean
  /** The scene has a real building around it (floors above can be cut away). */
  canCutAway: boolean
  onToggleAbove(): void
  section: boolean
  onToggleSection(): void
  sectionZ: number
  sectionRange: [number, number]
  onSectionZ(z: number): void
  measure: boolean
  onToggleMeasure(): void
  onScreenshot(): void
}

function ModeMenu({ mode, onMode, hasFocus }: Pick<ToolbarProps, 'mode' | 'onMode' | 'hasFocus'>) {
  const [open, setOpen] = useState(false)
  const wrapRef = useRef<HTMLDivElement>(null)
  const current = VIEW_MODES.find((m) => m.id === mode) ?? VIEW_MODES[0]

  useEffect(() => {
    if (!open) return
    const onDown = (e: PointerEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('pointerdown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('pointerdown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  return (
    <div className={`lv-mode${open ? ' is-open' : ''}`} ref={wrapRef}>
      <button
        type="button"
        className="lv-tb-btn lv-mode-btn"
        data-tip="View mode"
        data-key="V X C I"
        aria-label={`View mode: ${current.label}`}
        aria-haspopup="menu"
        aria-expanded={open}
        onMouseDown={keepFocus}
        onClick={() => setOpen((o) => !o)}
      >
        <span>{current.label}</span>
        <IconChevron />
      </button>
      {open && (
        <div className="lv-menu" role="menu" aria-label="View mode">
          {VIEW_MODES.map((m) => {
            const needsFocus = m.id === 'context' || m.id === 'isolate'
            const disabled = needsFocus && !hasFocus
            return (
              <button
                key={m.id}
                type="button"
                role="menuitemradio"
                aria-checked={m.id === mode}
                className={`lv-menu-item${m.id === mode ? ' is-active' : ''}`}
                disabled={disabled}
                onMouseDown={keepFocus}
                onClick={() => {
                  onMode(m.id)
                  setOpen(false)
                }}
              >
                <span className="lv-menu-main">
                  <span className="lv-menu-label">{m.label}</span>
                  <span className="lv-menu-tip">{disabled ? 'Select a clash or element first' : m.tip}</span>
                </span>
                <kbd className="lv-kbd">{m.key}</kbd>
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}

/** One menu for how the scene looks: realistic parts (R), whole building (W), ceiling and slab (K). */
function LookMenu(p: ToolbarProps) {
  const [open, setOpen] = useState(false)
  const wrapRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onDown = (e: PointerEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('pointerdown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('pointerdown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  const items: { key: string; label: string; tip: string; on: boolean; disabled?: boolean; toggle(): void }[] = [
    {
      key: 'R',
      label: 'Realistic',
      tip: p.realisticBlocked
        ? 'Too many elements: simple boxes are used'
        : 'Steel, ducts, pipes and trays; off for simple boxes',
      on: p.realistic,
      disabled: p.realisticBlocked,
      toggle: p.onToggleRealistic,
    },
    {
      key: 'W',
      label: 'Whole building',
      tip: 'The building around the void; off for the ceiling void only',
      on: p.building,
      toggle: p.onToggleBuilding,
    },
    {
      key: 'E',
      label: 'MEP only',
      tip: p.building ? 'Services and structure only: no walls, glass, slabs or ceilings' : 'Whole building only',
      on: p.building && p.mepOnly,
      disabled: !p.building,
      toggle: p.onToggleMep,
    },
    {
      key: 'U',
      label: 'Show floors above',
      tip: !p.building || !p.canCutAway ? 'Whole building of an uploaded building only' : 'Off: floors above this storey are see-through',
      on: p.building && p.canCutAway && p.showAbove,
      disabled: !p.building || !p.canCutAway,
      toggle: p.onToggleAbove,
    },
    {
      key: 'K',
      label: 'Ceiling & slab',
      tip: p.realistic ? 'Suspended ceiling grid and the slab above' : 'Realistic look only',
      on: p.realistic && p.ceiling,
      disabled: !p.realistic,
      toggle: p.onToggleCeiling,
    },
  ]
  const label = `${p.realistic ? 'Realistic' : 'Simple'} · ${p.building ? 'Whole building' : 'Ceiling void'}`
  // Always shown next to the icon, so the menu is easy to find: what the camera is framing.
  const short = p.building ? 'Building' : 'Void'

  return (
    <div className={`lv-mode lv-look${open ? ' is-open' : ''}`} ref={wrapRef}>
      <button
        type="button"
        className="lv-tb-btn lv-mode-btn"
        data-tip="Look"
        data-key="R W E U K"
        aria-label={`Look: ${label}`}
        aria-haspopup="menu"
        aria-expanded={open}
        onMouseDown={keepFocus}
        onClick={() => setOpen((o) => !o)}
      >
        {p.building ? <IconBuilding /> : p.realistic ? <IconRealistic /> : <IconBoxes />}
        <span className="lv-look-label">{short}</span>
        <IconChevron />
      </button>
      {open && (
        <div className="lv-menu" role="menu" aria-label="Look">
          {items.map((it) => (
            <button
              key={it.key}
              type="button"
              role="menuitemcheckbox"
              aria-checked={it.on}
              className={`lv-menu-item${it.on ? ' is-active' : ''}`}
              disabled={it.disabled}
              onMouseDown={keepFocus}
              onClick={it.toggle}
            >
              <span className={`lv-check${it.on ? ' is-on' : ''}`} aria-hidden="true" />
              <span className="lv-menu-main">
                <span className="lv-menu-label">{it.label}</span>
                <span className="lv-menu-tip">{it.tip}</span>
              </span>
              <kbd className="lv-kbd">{it.key}</kbd>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

export function Toolbar(p: ToolbarProps) {
  const [zMin, zMax] = p.sectionRange
  return (
    <>
      <div className="lv-toolbar" role="toolbar" aria-label="3D view controls">
        <div className="lv-seg" role="group" aria-label="Camera view">
          {VIEW_PRESETS.map((v) => (
            <button
              key={v.id}
              type="button"
              className={`lv-tb-btn lv-seg-btn${p.view === v.id ? ' is-active' : ''}`}
              data-tip={v.tip}
              data-key={v.key}
              aria-label={`${v.tip} (${v.key})`}
              aria-pressed={p.view === v.id}
              onMouseDown={keepFocus}
              onClick={() => p.onView(v.id)}
            >
              {v.label}
            </button>
          ))}
        </div>
        <ToolButton
          tip={p.ortho ? 'Orthographic view (on)' : 'Orthographic view'}
          k="O"
          pressed={p.ortho}
          onClick={p.onToggleOrtho}
          icon={p.ortho ? <IconOrtho /> : <IconPerspective />}
        />
        <span className="lv-sep" aria-hidden="true" />
        <ToolButton tip="Fit all" k="A" onClick={p.onFitAll} icon={<IconFitAll />} />
        <ToolButton
          tip={p.focusLabel ?? 'Select a clash or element to frame'}
          k="F"
          disabled={p.focusLabel === null}
          onClick={p.onFrameFocus}
          icon={<IconTarget />}
        />
        <ToolButton tip="Home view" k="H" onClick={p.onHome} icon={<IconHome />} />
        <span className="lv-sep" aria-hidden="true" />
        <ModeMenu mode={p.mode} onMode={p.onMode} hasFocus={p.hasFocus} />
        <LookMenu {...p} />
        <span className="lv-sep" aria-hidden="true" />
        <ToolButton tip="Labels" k="L" pressed={p.labels} onClick={p.onToggleLabels} icon={<IconLabels />} />
        <ToolButton tip="Section box" k="S" pressed={p.section} onClick={p.onToggleSection} icon={<IconSection />} />
        <ToolButton tip="Measure" k="M" pressed={p.measure} onClick={p.onToggleMeasure} icon={<IconMeasure />} />
        <ToolButton tip="Save image" k="P" onClick={p.onScreenshot} icon={<IconCamera />} />
      </div>
      {p.section && (
        <div className="lv-section lv-panel">
          <label className="lv-section-label" htmlFor="lv-section-range">
            Section top
          </label>
          <input
            id="lv-section-range"
            className="lv-range"
            type="range"
            min={zMin}
            max={zMax}
            step={10}
            value={Math.min(zMax, Math.max(zMin, p.sectionZ))}
            aria-label="Section top height in millimetres"
            onChange={(e) => p.onSectionZ(Number(e.target.value))}
          />
          <span className="lv-section-value mono">{Math.round(p.sectionZ)} mm</span>
        </div>
      )}
    </>
  )
}

// ---------------------------------------------------------------- legend and scale

export interface LegendItem {
  key: string
  label: string
  color: string
  style?: 'dot' | 'ring' | 'dashed' | 'box'
}

export function Legend({ items }: { items: LegendItem[] }) {
  if (items.length === 0) return null
  return (
    <ul className="lv-legend lv-panel" aria-label="Legend">
      {items.map((it) => (
        <li key={it.key} className="lv-legend-item">
          <span
            className={`lv-sw lv-sw-${it.style ?? 'dot'}`}
            style={{ '--c': it.color } as CSSProperties}
            aria-hidden="true"
          />
          <span className="lv-legend-label">{it.label}</span>
        </li>
      ))}
    </ul>
  )
}

export function ScaleHint({
  measure,
  ceilingGrid = false,
  note = null,
}: {
  measure: boolean
  /** The 600 mm suspended-ceiling grid is shown instead of the 500 mm grid. */
  ceilingGrid?: boolean
  /** A short notice, e.g. that simple boxes are used for a busy scene. */
  note?: string | null
}) {
  return (
    <div className="lv-scale lv-panel">
      <span className="lv-scale-grid">
        <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1"
          aria-hidden="true">
          <rect x=".5" y=".5" width="9" height="9" />
          <path d="M5 .5v9M.5 5h9" opacity=".6" />
        </svg>
        {ceilingGrid ? '600 mm ceiling grid' : '500 mm grid'}
      </span>
      {note && (
        <>
          <span className="lv-scale-sep" aria-hidden="true" />
          <span className="lv-scale-note">{note}</span>
        </>
      )}
      <span className="lv-scale-sep" aria-hidden="true" />
      <span className="lv-hint">
        {measure
          ? 'Click two points on elements to measure · Esc to stop'
          : 'Drag to orbit · Right-drag to pan · Scroll to zoom · Double-click to focus'}
      </span>
    </div>
  )
}

// ---------------------------------------------------------------- details card

export function DetailsCard({
  element: el,
  color,
  clashIds,
  onClose,
}: {
  element: Element
  color: string
  clashIds: string[]
  onClose(): void
}) {
  const size = sizeOf(el)
  const fixed = el.movable === false || el.system === 'structure'
  return (
    <section className="lv-card lv-panel" aria-label={`Details of ${el.id}`}>
      <header className="lv-card-head">
        <span className="lv-dot" style={{ background: color }} aria-hidden="true" />
        <span className="lv-card-id mono">{el.id}</span>
        <span className="lv-kind">{KIND_LABEL[el.kind] ?? el.kind}</span>
        <button type="button" className="lv-close" aria-label="Close details" onMouseDown={keepFocus} onClick={onClose}>
          <IconClose />
        </button>
      </header>
      <div className="lv-card-name">{el.name}</div>
      <dl className="lv-props">
        <dt>System</dt>
        <dd>{SYSTEM_LABEL[el.system] ?? el.system}</dd>
        <dt>Kind</dt>
        <dd>{KIND_LABEL[el.kind] ?? el.kind}</dd>
        <dt>Size</dt>
        <dd>
          {size.text}
          <span className="lv-caption">{size.label}</span>
        </dd>
        <dt>Level</dt>
        <dd>z {zRangeText(el)}</dd>
        <dt>Can move</dt>
        <dd>{fixed ? 'No (fixed)' : 'Yes'}</dd>
        <dt>Fixed level</dt>
        <dd>{el.fixed_z ? 'Yes' : 'No'}</dd>
        <dt>Can resize</dt>
        <dd>{el.can_resize ? 'Yes' : 'No'}</dd>
        {el.openings && (
          <>
            <dt>Web openings</dt>
            <dd>
              up to {el.openings.max_size_mm} mm, zone {el.openings.zone[0]}–{el.openings.zone[1]}
            </dd>
          </>
        )}
      </dl>
      {clashIds.length > 0 && (
        <footer className="lv-card-foot">
          {clashIds.map((id) => (
            <span key={id} className="lv-clash-tag">
              In clash {id}
            </span>
          ))}
        </footer>
      )}
    </section>
  )
}

// ---------------------------------------------------------------- measurements

export function MeasurePanel({
  items,
  pending,
  onRemove,
  onClear,
}: {
  items: Measurement[]
  pending: boolean
  onRemove(id: number): void
  onClear(): void
}) {
  return (
    <section className="lv-measure lv-panel" aria-label="Measurements">
      <header className="lv-measure-head">
        <span className="lv-measure-title">Measurements</span>
        <button
          type="button"
          className="lv-text-btn"
          disabled={items.length === 0}
          onMouseDown={keepFocus}
          onClick={onClear}
        >
          Clear
        </button>
      </header>
      {pending && <p className="lv-measure-note is-pending">First point set, click a second point</p>}
      {items.length === 0 && !pending && <p className="lv-measure-note">Click two points on element surfaces.</p>}
      {items.length > 0 && (
        <ol className="lv-measure-list">
          {items.map((m, i) => {
            const dx = Math.round(m.b[0] - m.a[0])
            const dy = Math.round(m.b[1] - m.a[1])
            const dz = Math.round(m.b[2] - m.a[2])
            const dist = Math.hypot(m.b[0] - m.a[0], m.b[1] - m.a[1], m.b[2] - m.a[2])
            return (
              <li key={m.id} className="lv-measure-row">
                <span className="lv-measure-idx">{i + 1}</span>
                <span className="lv-measure-body">
                  <span className="lv-measure-dist">{Math.round(dist)} mm</span>
                  <span className="lv-measure-delta mono">
                    Δx {dx} · Δy {dy} · Δz {dz}
                  </span>
                </span>
                <button
                  type="button"
                  className="lv-close lv-close-sm"
                  aria-label={`Remove measurement ${i + 1}`}
                  onMouseDown={keepFocus}
                  onClick={() => onRemove(m.id)}
                >
                  <IconClose />
                </button>
              </li>
            )
          })}
        </ol>
      )}
    </section>
  )
}

// ---------------------------------------------------------------- empty state

export function EmptyState({ title, text }: { title: string; text?: string }) {
  return (
    <div className="lv-empty" role="status">
      <div className="lv-empty-title">{title}</div>
      {text && <div className="lv-empty-text">{text}</div>}
    </div>
  )
}
