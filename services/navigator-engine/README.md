# services/navigator-engine — Navigator (Agent Orchestration)

LangGraph stateful agent graphs with explicit `interrupt()` HITL nodes, plus Create/Pages export
(`python-pptx`, WeasyPrint). Backs the `apps/web` Navigator views. **No code yet** (relates to T-005).

> Boundary rule: calls **Lighthouse** for all inference and **Harbour** for all data — never an LLM SDK
> or raw documents directly. See `.agents/skills/pillar-boundaries/`.
