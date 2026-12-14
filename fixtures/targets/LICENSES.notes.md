## Notes

- **Claude Code CLI** (`@anthropic-ai/claude-code`, installed from npm into the `claude-code`
  sandbox image; never fetched or vendored as source) is proprietary software used under
  Anthropic's Commercial Terms. The licence check above covers BMAD-METHOD, the repo the
  Claude Code target works with.
- **BMAD-METHOD** is MIT; its LICENSE adds a trademark notice for the BMad names, which
  restricts use of the names, not the code. Telltale refers to it by name only.
- Target sources are not committed: `src/` folders are gitignored and re-fetched at the
  pinned commit; only `SNAPSHOT.md` (commit, licence, date) is committed per target.
- **sdlc-pipeline** is ours: written in this repo for the Telltale demo (DECISIONS.md D-12),
  committed under `fixtures/targets/sdlc-pipeline/src/` and distributed under the same terms
  as the rest of the repository (`NOTICE.md`). Its pin is the sha256 digest of the source tree.
- **Dropped targets (D-12, D-13):** MetaGPT (Python < 3.12, broken install) and
  claude-quickstarts `agents/` are no longer demo targets; their snapshots were removed.
