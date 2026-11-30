# Git Standards

## Submissions are not pushes

The bootcamp repo (`Techjays-Internal/RiseUp2027`) takes code only through `bootcamp-submit`; manual
pushes to it are disabled. `bootcamp-submit` snapshots the folder as it is (uncommitted changes
included, no git history) and excludes `.env`, virtualenvs, caches and everything in `.gitignore`.
One submission per week, final once made. See the `rise-up` skill.

A local git repo (or your own remote) is still useful for history between submissions.

## Commit messages

```
<type>(<scope>): <description>
```

Types: `feat`, `fix`, `refactor`, `docs`, `test`, `chore`, `eval` (golden set or eval runner changes).
Scopes: `agent`, `tools`, `graph`, `trace`, `evals`, `docs`.

Examples:
```
feat(graph): add loop-detection node before tools
eval(evals): add 10 adversarial cases for week 2
fix(tools): return SQLite errors as is_error results
```

Imperative mood, first line at most 72 characters, no period.

## Don'ts

- Don't commit `.env`, keys, `traces/`, `data/demo/` (rebuilt from the seed), `data/profile.md` or `.local/`.
- Don't commit large binaries; keep data under 95 MB a file (the submit tool refuses more).
- Don't mix formatting changes with logic changes.
