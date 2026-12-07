// Small 1.5px-stroke line icons for the run trace. Inline SVG, sized by font size (1em).

import type { ReactNode } from 'react'

function Svg({ children, title }: { children: ReactNode; title?: string }) {
  return (
    <svg
      className="runs-icon"
      viewBox="0 0 24 24"
      width="1em"
      height="1em"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.5}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden={title ? undefined : true}
      role={title ? 'img' : undefined}
    >
      {title ? <title>{title}</title> : null}
      {children}
    </svg>
  )
}

/** A list: list_clashes. */
export const IconList = () => (
  <Svg>
    <path d="M9 6h11M9 12h11M9 18h11" />
    <circle cx="4.5" cy="6" r="1" />
    <circle cx="4.5" cy="12" r="1" />
    <circle cx="4.5" cy="18" r="1" />
  </Svg>
)

/** A magnifier: inspect_clash. */
export const IconSearch = () => (
  <Svg>
    <circle cx="11" cy="11" r="6.5" />
    <path d="m20 20-4.4-4.4" />
  </Svg>
)

/** A ruler and check: try_fix (a geometry check). */
export const IconCheckFix = () => (
  <Svg>
    <path d="M4 17 17 4l3 3L7 20H4z" />
    <path d="m8.5 12.5 1.5 1.5M11.5 9.5 13 11M14.5 6.5 16 8" />
  </Svg>
)

/** A paper plane: submit_options. */
export const IconSend = () => (
  <Svg>
    <path d="M21 3 10 14" />
    <path d="m21 3-7 18-4-7-7-4z" />
  </Svg>
)

/** A wrench: any other tool. */
export const IconTool = () => (
  <Svg>
    <path d="M14.7 6.3a4 4 0 0 0-5.4 5.2L4 16.8V20h3.2l5.3-5.3a4 4 0 0 0 5.2-5.4l-2.5 2.5-2.5-2.5z" />
  </Svg>
)

/** A sparkle: a model call. */
export const IconSpark = () => (
  <Svg>
    <path d="M12 3c.6 4.2 2.8 6.4 7 7-4.2.6-6.4 2.8-7 7-.6-4.2-2.8-6.4-7-7 4.2-.6 6.4-2.8 7-7z" />
    <path d="M19 16.5c.2 1.4.9 2.1 2 2.3-1.1.2-1.8.9-2 2.2-.2-1.3-.9-2-2-2.2 1.1-.2 1.8-.9 2-2.3z" />
  </Svg>
)

/** A play mark: run start. */
export const IconPlay = () => (
  <Svg>
    <circle cx="12" cy="12" r="8.5" />
    <path d="m10 8.5 5 3.5-5 3.5z" />
  </Svg>
)

/** A flag: run end. */
export const IconFlag = () => (
  <Svg>
    <path d="M5 21V4" />
    <path d="M5 4h11l-2 4 2 4H5" />
  </Svg>
)

export const IconDownload = () => (
  <Svg>
    <path d="M12 4v11" />
    <path d="m7 10 5 5 5-5" />
    <path d="M5 20h14" />
  </Svg>
)

export const IconChevron = ({ open }: { open?: boolean }) => (
  <svg
    className={`runs-icon runs-chevron${open ? ' is-open' : ''}`}
    viewBox="0 0 24 24"
    width="1em"
    height="1em"
    fill="none"
    stroke="currentColor"
    strokeWidth={1.5}
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden
  >
    <path d="m9 6 6 6-6 6" />
  </svg>
)

export const IconRefresh = () => (
  <Svg>
    <path d="M20 12a8 8 0 1 1-2.3-5.7" />
    <path d="M20 4v4.5h-4.5" />
  </Svg>
)

export const IconClock = () => (
  <Svg>
    <circle cx="12" cy="12" r="8.5" />
    <path d="M12 7.5V12l3 2" />
  </Svg>
)

export function ToolIcon({ name }: { name: string }) {
  switch (name) {
    case 'list_clashes':
      return <IconList />
    case 'inspect_clash':
      return <IconSearch />
    case 'try_fix':
      return <IconCheckFix />
    case 'submit_options':
      return <IconSend />
    default:
      return <IconTool />
  }
}
