# .github/workflows

CI security gates land in **T-002**: `ci.yml` running pytest, ruff, Semgrep (incl. the pillar-boundary
rule), Gitleaks/Trivy, and the DeepEval golden-suite gate. Shared root - locked while any task is
`IN_PROGRESS`. **No workflow yet.**
