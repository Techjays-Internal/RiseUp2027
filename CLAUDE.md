# StandupCopilot — Claude instructions

## Architecture (strict)

Clean Architecture with three layers under `standup_copilot/`: **data / domain / presentation**.
- `domain/` (entities, rules, abstract repositories as `abc.ABC`, use cases) imports nothing from `data/` or `presentation/`, and no I/O libraries.
- `data/` implements domain abstractions (SQLite, tracer, SubAPI client, agent engines, mappers); never imports `presentation/`.
- `presentation/` = CLI + `di.py`; only `di.py` builds concrete `data` classes.
- SOLID strictly: one responsibility per class; extend with new classes (new `Tool`, new `AgentEngine`), not edits to existing branching; every implementation passes its interface's contract test suite; small interfaces (`TrackerReader` vs `TrackerWriter`); constructor injection only.
- `tests/test_architecture.py` enforces the import rules and must stay green.

## Obsidian notes vault (always keep in sync)

The Obsidian vault lives at `notes/Riseup/`. It is exposed through the `obsidian` MCP server (`.mcp.json`).
Use the obsidian MCP tools to read/write notes; fall back to Read/Write/Edit on `notes/Riseup/` only if the MCP is unavailable.

**After every completed task** (code change, decision, research, setup step, bug fix — anything that moves the project), before ending the turn:

1. **Log it** — append a dated entry to `Work-Log.md` (newest at top): what was done, why, files touched, and what's next.
2. **Create a new note** when the work produced something worth its own page (a feature, a design decision, a setup guide, an eval result, a debugging write-up). Name it `Title-With-Dashes.md`.
3. **Update existing notes** the work affects — e.g. tick off / revise items in `Standup-Copilot-Project-Plan.md`, add progress to the current week in `Engineering-3-Week-Playbook.md`, fill in `Saturday-Write-up-Template.md` content in a new weekly write-up note.
4. **Keep the index current** — every note must be linked from `Rise-Up-2027-Index.md` under "Notes in This Vault".

### Project docs are mirrored automatically
A hook (`.claude/hooks/sync_docs_to_obsidian.py`) copies every `.md` doc in the repo (outside `notes/`) into `notes/Riseup/Project-Docs/` and regenerates `Project-Docs.md` with wikilinks. Edit the source docs, never the mirrored copies. Link to a mirrored doc as `[[Project-Docs/<file-stem>|Title]]`.

### Note conventions
- YAML frontmatter with `tags` (always include `rise-up-2027` plus topic tags), `created`, and `updated` (YYYY-MM-DD).
- First line under the title: `> Back to [[Rise-Up-2027-Index|Rise Up 2027 Index]]`.
- Link related notes with `[[wikilinks]]`; prefer linking over duplicating content.
- Never put real customer data, names, or secrets in notes (bootcamp rule).
