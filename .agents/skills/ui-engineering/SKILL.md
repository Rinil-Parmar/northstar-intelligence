---
name: ui-engineering
description: Senior-level standards for all UI work in NorthStar's web app. Use whenever creating or editing anything under apps/web, choosing colors, spacing, type or layout, building or reviewing a React component, wiring the web app to a pillar, or making any visual decision. Combines frontend architecture, design-system tokens, accessibility, performance, and the NorthStar visual language into one source of truth.
---

# UI Engineering (NorthStar)

NorthStar is an enterprise banking operational workbench, not a marketing site and not a chatbot. The UI
has to read as an instrument a Risk Officer or a CISO would trust: precise, dense, calm, institutional.
Many people use it, so it must be trustworthy, accessible, fast, and consistent. I hold UI to the same bar
as the backend. This skill folds four lenses into one checklist: senior frontend engineer, frontend
architect, engineering manager, and professional UI developer. Apply it to every diff under `apps/web`.
If a change would break a rule here, fix the change, do not relax the rule.

Stack is locked (see `.agents/STACK.md`): Next.js 15 (App Router) + React + TypeScript, Tailwind,
Zustand, Recharts. The pillar boundary holds in the browser tier (see
`.agents/skills/pillar-boundaries/`): the web app calls Navigator, Harbour, and Lighthouse through
server-side route handlers, never an LLM SDK or the database directly.

## 0. The feel (read this first)

Linear's calm precision, Bloomberg's data clarity, Scotiabank's institutional authority. Light, crisp,
architectural. Decisions read as restraint.

Banned, because it reads as generic AI slop and destroys trust in a banking tool: purple or multi-color
gradients, glow and neon effects, heavy drop shadows, glassmorphism, oversized rounded "pill" cards,
emoji in the product chrome, hero imagery, and marketing copy. When in doubt, remove, align, and let the
data carry the screen.

## 1. Architecture (engineer + architect)

- Feature-first structure. Group by feature (navigator, harbour, lighthouse), not by file type.
- Server Components by default. Reach for a Client Component (`"use client"`) only when it needs state,
  effects, or event handlers. Keep client bundles small.
- One responsibility per component. A component either renders UI or orchestrates data, not both.
- No business logic in components. Fetching, mapping, and policy live in hooks or small service modules.
- BFF boundary. Every call to a pillar goes through a Next route handler under `app/api/*`. The browser
  never holds a service secret and never talks to a model or Postgres.
- Types everywhere. TypeScript strict mode on. Reuse the shared schemas from `packages/contracts` for
  anything that crosses to a pillar.
- Every screen designs its loading, empty, and error states up front.

## 2. State and data

- Prefer server state. Fetch in Server Components or route handlers and pass data down.
- Client state stays small. Zustand holds UI-only state: the active role, the active pillar, open menus.
- One source of truth per piece of state.

## 3. Design system and tokens

- Tokens are the single source of truth, in three layers: primitive, semantic (role, such as
  `--color-ink` or `--color-crimson`), and component. Components consume semantic tokens only.
- Never hardcode a hex, a raw pixel off the spacing scale, or a one-off font size in a component.
- Expose tokens as CSS variables and consume them through the Tailwind theme.

## 4. The NorthStar visual language

### Color (light, institutional)

Crisp white canvas, architectural slate for secondary surfaces, charcoal ink, 1px hairlines instead of
heavy cards. One institutional accent (crimson), used with intent, never as decoration.

| Token | Hex | Use | Notes |
|---|---|---|---|
| `--canvas` | `#FFFFFF` | Primary canvas | |
| `--panel` | `#F4F6F8` | Sidebar, secondary strips, table headers | cool slate |
| `--hairline` | `#DCE2E8` | 1px borders and dividers (use these, not shadows) | |
| `--ink` | `#111418` | Primary text and headings | about 17:1 on white (AAA) |
| `--ink-muted` | `#5B6470` | Secondary text, labels | about 5.8:1 (AA) |
| `--crimson` | `#EC111A` | Active pillar, Kill Switch, policy alerts: fills and indicators | bright, not for small text |
| `--crimson-ink` | `#A50B12` | Crimson used as text (alerts, active label) | about 6.4:1 (AA) |
| `--cobalt` | `#1D4ED8` | Harbour data and verification states, links | about 6.3:1 (AA) |
| `--emerald` | `#047857` | Passed guardrails, healthy, allowed | about 4.9:1 (AA) |
| `--amber` | `#B45309` | Caution, quarantined, discrepancy delta | about 4.5:1 (AA) |

Rules:
- Light theme is the product. Design light-first; a dark theme, if added, is a later token swap, never
  the default.
- Crimson is reserved. It means active pillar, a tripped Kill Switch, or a policy alert, and nothing
  else, so crimson on screen always means "pay attention". Use `--crimson` for fills and the status dot,
  `--crimson-ink` when it has to be text.
- Color carries meaning and is never the only signal: pair it with a label, icon, or text (WCAG 1.4.1).
- Hairlines over shadows. Separate with a 1px `--hairline`, not a drop shadow.

### Typography

- Display (section and panel titles): Space Grotesk.
- UI and reading prose: Inter.
- Data: JetBrains Mono with `tabular-nums` for every number and machine token: token cost (`$0.014`),
  latency (`412ms`), citation tags (`[1]`), redaction tokens (`tok_ca_sin_...`), trace IDs, scores.
- Scale 12 / 13 / 14 / 16 / 20 / 24 / 30. Body 14 at line-height 1.5 (this is a dense tool, not a blog).
  Weights 400, 500, 600, 700.

### Shape, spacing, motion

- Spacing: a 4px base scale (4, 8, 12, 16, 24, 32). Dense but breathing.
- Radius: 4 to 6px only. Controls and cards are crisp rectangles, not pills (pills are for status chips).
- Motion: 120 to 160ms, ease-out, for state and hover only. Honor `prefers-reduced-motion`.

### The persistent 3-pillar chrome

- Top bar, 52px: left is the `NorthStar Intelligence` wordmark; center is a segmented 3-pillar switcher
  (Navigator | Harbour | Lighthouse), the active one marked in crimson; right is the live
  `Control Plane` status pill (flips to crimson the instant a Kill Switch trips) and the role switcher
  (Wealth Advisor, Risk Officer, CISO Admin) so RBAC is demoable live.
- Secondary strip, 40px: swaps per pillar (Navigator: Notebooks, Create, Pages, Agents; Harbour:
  Ingestion, PII & RBAC, Lineage; Lighthouse: Guardrails & Kill Switch, Token Router, E-23 Registry,
  Traces). The live module is active; the rest are visibly "next".

### Make trust visible (signature patterns)

Design toward these; they are what make a banking AI tool credible. Build them as the pillars gain the
data to back them:
- Scope and privacy ribbon: state what the AI can and cannot see (for example "Scope: Harbour Compliance
  Collection, PII auto-masked, zero external training").
- Pre-flight agent plan card: show a numbered plan with Approve and Run before a multi-step agent acts
  (Human-in-the-Loop as a clean shape, not a modal).
- Citation and discrepancy split-pane: clicking a citation badge highlights the exact source; conflicting
  numbers render side by side in an amber or crimson delta.
- Live telemetry: show the Token Economics route, PII redacted count, faithfulness, and trace ID, so all
  three pillars are visible working together on one screen.
- Red-team banner: a simulate-attack control that visibly lights the blocked step in crimson and logs the
  E-23 event.

## 5. Accessibility (non-negotiable, WCAG 2.2 AA)

- Contrast: at least 4.5:1 for normal text, 3:1 for large text and UI boundaries. The palette passes when
  you use `--ink` and `--ink-muted` for text and the `-ink` crimson for crimson text; keep it that way.
- Target size: interactive targets at least 24x24 CSS px (WCAG 2.2).
- Keyboard: everything works without a mouse. Visible `focus-visible` rings, logical order, no traps.
- Semantics first: real `button`, `a`, `nav`, `label`, `table`. ARIA only to fill a gap. Every input has
  a label.
- Honor `prefers-reduced-motion`. Tab through the flagship flow and run a screen reader before "done".

## 6. Performance

- Server Components and streaming first; code-split heavy client islands; lazy-load below the fold.
- Avoid request waterfalls; keep first-load client JS small; profile what feels slow.
- Use `next/font` for the three families and `next/image` for images.

## 7. Consistency and craft (engineering manager)

- Reuse before you build. A second nearly-identical component is a bug.
- One accent, lots of hairline structure, everything on the grid and aligned to a baseline.
- Polish the unglamorous states: skeletons, empty states with a next action, and plain human error
  messages (no stack traces, no blame).
- Copy is part of the UI: short, concrete, institutional. No jargon in labels, no marketing voice.

## Review checklist (apply to every UI diff)

- [ ] Light, institutional, no banned effects (no gradients, glow, heavy shadows, pills-as-cards).
- [ ] Semantic tokens only; no hardcoded hex, and no spacing or type value off the scale.
- [ ] Crimson used only for active pillar, Kill Switch, or alerts.
- [ ] Numbers and machine tokens are JetBrains Mono with tabular-nums.
- [ ] WCAG 2.2 AA: contrast, 24px+ targets, keyboard path, visible focus, labels; color never the only signal.
- [ ] Server Component unless it genuinely needs interactivity.
- [ ] Every pillar call goes through a BFF route handler; no LLM SDK or DB access from the browser.
- [ ] Loading, empty, and error states are all present.
- [ ] An existing component or token was reused where one already fit.

If a box fails, fix the diff. Trust is the product; the UI either earns it or spends it.
