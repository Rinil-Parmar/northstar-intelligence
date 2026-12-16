# services/lighthouse-control - Lighthouse (Control Plane)

AI delivery & control plane: CISO guardrails (LLM-Guard, OPA), Redis **agent kill switch**, Token
Economics router (LiteLLM), OSFI E-23 model registry, and trace fan-out. **No code yet** (T-004).

All Navigator inference routes through here. Every request is guarded, budgeted, kill-switch-checked,
and E-23 audit-logged (`trace_id`, `model_id`, `pii_redacted_count`, `policy_decision`).
