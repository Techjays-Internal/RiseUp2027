---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "docs/superpowers/specs/2026-12-03-action-items-and-settings-design.md"
updated: 2026-12-11
---

> [!info] Mirrored from `docs/superpowers/specs/2026-12-03-action-items-and-settings-design.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# Action-items page + Settings tab — design (short)

Date: 2026-12-03 · Status: approved

## Intent
The page is a daily tool: the first screen shows only results (action items),
everything you set once lives in a Settings tab. Capture every Gemini "Notes"
email, not just standups.

## Design (as approved)
- **Action items tab:** "Fetch latest notes" + one-line result (failures listed
  in an expander with Gmail links). One table of every tracker item across all
  meetings: date (last seen), meeting, type, owner, item, due, state, first seen.
  Newest first, sort toggle; filters: owner (multi), date range (default last
  14 days), meeting, open only.
- **Settings tab:** Gmail accounts (list, Reconnect/Disconnect, email box +
  "Sign in with Google" in a form so the first click isn't lost); model gateway
  (SubAPI) URL, API key (password; blank keeps the saved one), model; engine;
  title filter (blank = all). Save writes the project `.env`
  (`STANDUP_ENV_FILE` overrides the path, file 0600) and updates the running
  process; "Test connection" sends a 1-token request with the saved values.
- **Capture:** default title filter is none (was `standup`). Gmail query still
  `from:gemini-notes@google.com subject:Notes` — other "Notes" emails have no
  Gemini Doc to extract.

## Approaches
Inline TDD build (chosen) vs subagent-driven: small, tightly coupled UI change.
Settings persistence: `.env` (chosen — already the config the CLI and gateway
clients read) vs a JSON settings file (a second config source to reconcile).

## Architecture
- domain `repositories/settings_store.py`: `SettingsStore` (`get`, `save`);
  data `DotenvSettingsStore` + `InMemorySettingsStore`, shared contract.
- data `datasources/llm_client.py`: `ping_gateway(base_url, api_key, model)`.
- presentation: `di.load_settings/save_settings/check_gateway`; pure helpers in
  `web_helpers` (`item_rows`, `filter_item_rows`, `item_owners`); `web.py` in
  two `st.tabs`.
