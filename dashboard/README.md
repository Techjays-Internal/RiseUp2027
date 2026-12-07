# Telltale dashboard

React + Vite + TypeScript + Tailwind. Built into `../server/static`, served by telltale-server.

```bash
npm ci                          # once
npm run dev:mock                # http://127.0.0.1:5173 on MSW mocks (no server needed)
npm run dev                     # proxies /api and /ingest to TELLTALE__SERVER__HOST:PORT (default 127.0.0.1:8080)
npm run build                   # production build into ../server/static (git-ignored)
npm test                        # contract drift + typecheck + Vitest + Playwright (make test M=M10)
npm run test:e2e -- --real-only # build + real telltale-server with fixtures + e2e/real (needs uv)
npm run lint                    # ESLint + Prettier
npm run gen                     # regenerate src/api/*.gen.* after core/api/openapi.yaml changes
npx playwright install chromium # once, for the e2e suite (skipped with a message if missing)
```

Pages: Overview, Findings (+ detail and verdicts), Sessions (virtualised call tree, payload on
click), Endpoints (inline rename locks the name, targeted scan for unfitted), Scans (timeline,
coverage, node reports, patch diff, live progress), Tokens. `make demo-M10` runs the dashboard on
the real server with the fixtures, the real-server e2e and saves screenshots to
`docs/progress/screens/M10-*.png` (`scripts/demo_m10.sh --keep` leaves it running).

Stage demo (D01, D-23): `/demo` is the launch page (one tile per demo repo; Launch opens
`/demo/<target>/instrument` in a new tab, which links to `/demo/<target>/monitor`, the Sensor
monitor). `/demo/console` is the M13 all-targets console (Run all, presenter mode). The whole
dashboard uses the dark observability theme (`src/index.css`, `src/theme.ts`).
`scripts/demo_assets.sh` (or `make demo-D01`) regenerates the screenshots and backup video in
`docs/demo/assets/`.

Settings: `VITE_TELLTALE_*` build-time variables (see `src/config.ts`); dev server host/port via
`TELLTALE__DASHBOARD__HOST` / `TELLTALE__DASHBOARD__PORT`.
