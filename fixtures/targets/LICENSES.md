# Demo target licenses

Written by `scripts/fetch_targets.py` from the license file in each pinned snapshot.
Fetch refuses a non-permissive or missing license unless the target sets
`allow_license: true` with `allow_license_reason` (M12-T01-B1).

| Target | Status | Repo | Commit | Declared | Detected | File | Verdict | Checked |
|---|---|---|---|---|---|---|---|---|
| sdlc-pipeline | confirmed | in-repo `fixtures/targets/sdlc-pipeline/src` | `241a696d2410` (in-repo) | LicenseRef-Telltale | LicenseRef-Telltale | NOTICE.md | ours (in-repo, written for the demo; D-12) | 2026-12-11 |
| claude-code-bmad | confirmed | https://github.com/bmad-code-org/BMAD-METHOD.git | `c978bf8542c3` (v7.2.0) | MIT | MIT | LICENSE | permissive (MIT) | 2026-12-11 |
| react-agent | confirmed | https://github.com/langchain-ai/react-agent.git | `1aed783f714f` (main) | MIT | MIT | LICENSE | permissive (MIT) | 2026-12-11 |
| mini-swe-agent | confirmed | https://github.com/SWE-agent/mini-swe-agent.git | `a83fcae82d2a` (v2.4.6) | MIT | MIT | LICENSE.md | permissive (MIT) | 2026-12-11 |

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
