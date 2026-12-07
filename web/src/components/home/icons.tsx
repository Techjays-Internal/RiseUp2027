// Simple 1.5px-stroke line icons for the Home page. Decorative: hidden from assistive tech.

import type { ReactNode } from 'react'

function Svg({ children, size = 24 }: { children: ReactNode; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.5}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {children}
    </svg>
  )
}

/** Magnifier over a box: read the clash and its surroundings. */
export const IconInspect = () => (
  <Svg>
    <circle cx="10.5" cy="10.5" r="6.5" />
    <path d="M15.5 15.5 20 20" />
    <rect x="8.25" y="8.25" width="4.5" height="4.5" rx="0.75" />
  </Svg>
)

/** Four-way arrows: move, resize or open. */
export const IconTry = () => (
  <Svg>
    <path d="M12 3.5v17M3.5 12h17" />
    <path d="m9.5 6 2.5-2.5L14.5 6M9.5 18l2.5 2.5 2.5-2.5M6 9.5 3.5 12 6 14.5M18 9.5l2.5 2.5-2.5 2.5" />
  </Svg>
)

/** Shield with a check: geometry proves the fix. */
export const IconVerify = () => (
  <Svg>
    <path d="M12 3.5 18.5 6v5.2c0 4.1-2.7 7.6-6.5 9.3-3.8-1.7-6.5-5.2-6.5-9.3V6L12 3.5Z" />
    <path d="m9 12 2.2 2.2L15.2 10" />
  </Svg>
)

/** A person: the coordinator decides. */
export const IconDecide = () => (
  <Svg>
    <circle cx="12" cy="8" r="3.5" />
    <path d="M5 20c.9-3.5 3.7-5.8 7-5.8s6.1 2.3 7 5.8" />
  </Svg>
)

/** I-beam profile: structure. */
export const IconBeam = () => (
  <Svg>
    <path d="M5.5 4.5h13M5.5 19.5h13M12 4.5v15" />
  </Svg>
)

/** Spirit level: drains keep their level. */
export const IconLevel = () => (
  <Svg>
    <rect x="3" y="8" width="18" height="8" rx="4" />
    <path d="M10 8v8M14 8v8" />
    <circle cx="12" cy="12" r="0.9" />
  </Svg>
)

/** Duct cross-section with its kept area. */
export const IconArea = () => (
  <Svg>
    <rect x="3.5" y="6" width="17" height="12" rx="1.5" />
    <rect x="6.5" y="9" width="11" height="6" rx="0.75" strokeDasharray="2 2" />
  </Svg>
)

/** A struck-through document: hidden instructions are ignored. */
export const IconIgnore = () => (
  <Svg>
    <path d="M7 3.5h7l4 4v13H7z" />
    <path d="M14 3.5v4h4M9.5 12h4M9.5 15h5" />
    <path d="m4 4 16 16" />
  </Svg>
)

/** Speech bubble: Luna says so. */
export const IconSay = () => (
  <Svg size={20}>
    <path d="M4.5 5.5h15v10h-8l-4 3.5v-3.5h-3z" />
    <path d="M8.5 10.5h7" />
  </Svg>
)

export const IconChevron = () => (
  <Svg size={16}>
    <path d="m9 6 6 6-6 6" />
  </Svg>
)
