export const NAV_ITEMS = [
  { to: "/", label: "Overview", end: true },
  { to: "/findings", label: "Findings", end: false },
  { to: "/sessions", label: "Sessions", end: false },
  { to: "/endpoints", label: "Endpoints", end: false },
  { to: "/scans", label: "Scans", end: false },
  { to: "/tokens", label: "Tokens", end: false },
  { to: "/demo", label: "Demo", end: false },
] as const;
