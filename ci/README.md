# CI workflow

`github-actions.yml` is the project's GitHub Actions workflow. In the project repository it lives
at `.github/workflows/ci.yml` and runs on every push to `main`: ruff lint and format check, the
offline Python tests with a coverage floor of 85%, and the browser-helper tests.

The bootcamp submission repository does not accept files under `.github/workflows/` (its push
app has no workflows permission), so this submission carries the same file here.
