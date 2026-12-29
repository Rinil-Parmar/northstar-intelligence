# .github/workflows

`ci.yml` runs on every pull request and on `main`:

- `lint-and-test`: ruff and the three service test suites against Postgres.
- `security-scan`: Gitleaks and Semgrep.
- `web`: type-check and build.
- `llm-eval-gate`: the golden suite and the attack tests in `evals/`.
- `dependencies`: fails if a Python or web package has a known hole, and keeps a list of everything we ship
  (SBOM, CycloneDX) as the `sbom` artifact of the run.

Actions are pinned to a commit, with the version in a comment. Shared root: locked while any other task is
`IN_PROGRESS`.
