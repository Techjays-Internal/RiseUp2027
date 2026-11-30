# Feature Plan V2 — territory map, outlets, roster, richer evals

**STATUS: all 9 features built & browser-verified (2026-12-05).** Backend
regression green throughout (7/7 tests, 8/8 evals). New agents added:
development.py (swap/keep recommender, upgraded), roster.py (LangGraph roster
agent) — bringing the LangGraph agent family to 4 (coverage, devops, swap/keep,
roster), which is the payoff `tooling-strategy.md` predicted.


Architecture + build sequence for the 9 features requested 2026-12-05. Grouped
into 4 phases by dependency, so foundations land before the things that need
them. Each item notes: new data, new backend logic/agent, new screen.

## The 9 asks, mapped

| # | Ask | Phase |
|---|---|---|
| 1 | Report card wrongly links to Events — make a real **territory report page** (all SOs of the territory) | 1 |
| 2 | **Territory map** with shop markers; marker → high-level popup (assigned SO + a few details) | 2 |
| 3 | Marker CTA → **shop detail page** (products they take from us + more) | 2 |
| 4 | **Evaluations & scoring pages** — currently one summary card; make them precise/complete | 1 |
| 5 | AI recommends **swap-and-test vs keep-and-test** (not just swap/train) | 3 |
| 6 | TM assigns **multi-product training → assessment → AI product-fit** | 3 |
| 7 | **Automatic roster agent** — one click, rosters all SOs across products/outlets | 4 |
| 8 | **Day/time performance** per SO (which day + time slot they sell best) — feeds the recommender | 3 |
| 9 | TM can **create a new (sudden) absence/coverage event** for any SO | 1 |

## New data model

```
outlets                      -- the shops (new)
  outlet_id PK, name, territory_id FK, outlet_type (kirana|chemist|grocery|wholesale),
  lat REAL, lng REAL,         -- synthetic coords clustered inside the territory
  assigned_so_id FK nullable, monthly_footfall INT

outlet_products              -- what each shop takes from us (new)
  outlet_id FK, sku FK, units_per_month INT, PRIMARY KEY(outlet_id, sku)

so_daily_reports (extend)    -- add two columns for the day/time signal
  + visit_day_of_week TEXT    -- Mon..Sun, derived from a seeded calendar
  + visit_time_slot TEXT      -- morning | midday | evening

training_programs (extend)   -- support multi-product
  + target_skus TEXT          -- JSON list, superseding single target_sku (kept for back-compat)

absence_events               -- already supports manager-created; just needs a create endpoint + form (#9)
```

Shops get **synthetic lat/lng** clustered around a per-territory centre (each
region gets a base coordinate; outlets scatter within a small radius). No real
geocoding — consistent with the synthetic-data principle in `PRD.md` §8.

## New backend logic / agents

- **`outlets.py`** — seed + query: outlets per territory, outlet detail with
  its product mix, territory roll-up for the report page.
- **`daytime.py`** — aggregate DCR into per-SO best-day / best-time-slot, exposed
  as a signal the recommender and roster can read.
- **Recommender upgrade** (`development.py`) — add **"keep_and_test"** as a
  fourth-peer decision alongside swap/train/both, and feed day/time strength
  into the prompt + fallback.
- **Assessment→fit loop** (extend `training.py`) — when a multi-product training's
  assessment is completed, a bounded LLM call ranks which of the trained
  products best fits the SO. Same resilience pattern (retry + deterministic
  fallback) as every other agent.
- **Roster agent** (`roster.py`, new LangGraph) — deterministic candidate
  generation (who's certified/available/strong per outlet-cluster) → one bounded
  LLM pass to balance load & honour day/time strengths → validated roster →
  deterministic fallback (greedy best-fit) if the LLM is unavailable. This is
  agent #3 in the family, and the clearest payoff yet of the LangGraph choice in
  `../tooling-strategy.md` (many branches, a real optimise-or-fallback cycle).

## New / changed screens

- **Territory report page** (`/manager/territory/[territoryId]`) — replaces the
  bad report-card link. Header stats, the **map** with outlet markers, and a
  full **table of every SO in the territory** with their coverage + product-fit.
- **Shop detail page** (`/manager/outlet/[outletId]`) — product mix, assigned SO,
  footfall, recent activity.
- **Evaluations page** / **scoring page** — expand from one summary card to the
  full breakdown (every assessment with notes, score distribution, trend).
- **Roster page** (`/manager/roster`) — "Generate roster" button → the agent's
  output as an assignable grid/list.
- **New-event form** — a modal/section on the Events page to raise a sudden
  coverage event for any SO.

## Build sequence (what I'll do, in order)

**Phase 1 (foundations + quick wins, no map dependency):**
1. Fix the report-card link bug → point it at the new territory report route.
2. Outlets + outlet_products data model & seed (needed by #1-report, #2, #3).
3. New-event creation endpoint + form (#9) — small, self-contained.
4. Flesh out the Evaluations/scoring pages (#4) — data already exists.

**Phase 2 (map + shops):** territory report page with the map (#1, #2), shop
detail page (#3).

**Phase 3 (smarter recommender):** day/time aggregation (#8), swap-and-test vs
keep-and-test (#5), multi-product training → assessment → fit (#6).

**Phase 4 (roster):** the roster agent + page (#7) — last, because it consumes
outlets, day/time, and product-fit from the earlier phases.

## Map decision (made 2026-12-05)

**Real map — Leaflet + OpenStreetMap tiles** (react-leaflet). Implication
accepted: tiles need internet, so in the offline Docker/bootcamp-eval context
the base map won't render, but markers/popups still work on a blank canvas.
To make the tiles meaningful, outlet coordinates are seeded around **real
Indian region centres** (NORTH→Delhi, SOUTH→Bengaluru, WEST→Mumbai), so a
live map actually shows shops in plausible places. Leaflet is loaded only on
the map page (dynamic import, `ssr:false`) so it never affects other routes
or the offline-safe parts of the app.
