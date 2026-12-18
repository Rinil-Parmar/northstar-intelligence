---
name: ui-engineering
description: Senior-level standards for all UI work in NorthStar's web app. Use whenever creating or editing anything under apps/web, choosing colors, spacing, type or layout, building or reviewing a React component, wiring the web app to a pillar, or making any visual decision. Combines frontend architecture, design-system tokens, accessibility, performance, and the NorthStar visual language into one source of truth.
---

# UI Engineering (NorthStar)

The web app is the face of the platform and many people use it, so it has to be trustworthy,
accessible, fast, and consistent. I hold UI to the same bar as the backend. This skill folds four
lenses into one checklist: senior frontend engineer, frontend architect, engineering manager, and
professional UI developer. Apply it to every diff under `apps/web`. If a change would break a rule
here, fix the change, do not relax the rule.

Stack is locked (see `.agents/STACK.md`): Next.js 15 (App Router) + React + TypeScript, Tailwind,
Zustand, Recharts. The pillar boundary still holds in the browser tier (see
`.agents/skills/pillar-boundaries/`): the web app calls Navigator, Harbour, and Lighthouse through
server-side route handlers, never an LLM SDK or the database directly.

## 1. Architecture (engineer + architect)

- Feature-first structure. Group by feature (navigator, harbour, lighthouse), not by file type. Colocate
  a feature's components, hooks, and server code.
- Server Components by default. Reach for a Client Component (`"use client"`) only when it needs state,
  effects, or event handlers. Keep client bundles small.
- One responsibility per component. A component either renders UI or orchestrates data, not both. Push
  data fetching to Server Components or route handlers, keep presentational components pure and prop-driven.
- No business logic in components. Fetching, mapping, and policy live in hooks or small service modules.
- BFF boundary. Every call to a pillar goes through a Next route handler under `app/api/*` that proxies
  to the service. The browser never holds a service secret and never talks to a model or Postgres.
- Types everywhere. TypeScript strict mode on. Reuse the shared schemas from `packages/contracts` for
  anything that crosses to a pillar; do not redeclare them.
- Every screen designs its loading, empty, and error states up front, not as an afterthought.

## 2. State and data

- Prefer server state. Fetch in Server Components or route handlers and pass data down. Do not mirror
  server data in a global store.
- Client state stays small. Zustand holds UI-only state: the selected role, the active pillar, open
  menus. Derive values, do not store what you can compute.
- One source of truth per piece of state. No syncing the same value in two places.

## 3. Design system and tokens (professional UI developer)

- Tokens are the single source of truth, in three layers: primitive (raw values), semantic (role, such
  as `--color-text` or `--color-danger`), and component (a specific control). Components consume semantic
  tokens only.
- Never hardcode a hex, a raw pixel off the spacing scale, or a one-off font size in a component. If a
  value is not in the system, add it to the system first.
- Expose tokens as CSS variables and consume them through Tailwind theme config, so light and dark mode
  are a variable swap, not a rewrite.

## 4. The NorthStar visual language

The feel we are after: calm, editorial, data-dense but uncluttered, in the spirit of Mercury and Stripe.
Trust comes from clear hierarchy and restraint as much as from color. One accent, generous whitespace,
color used to carry meaning and nothing else.

### Color (semantic tokens, light mode)

| Token | Hex | Use | Contrast on white |
|---|---|---|---|
| `--color-bg` | `#F8FAFC` | App background | n/a |
| `--color-surface` | `#FFFFFF` | Cards, panels | n/a |
| `--color-border` | `#E2E8F0` | Hairlines, dividers | n/a |
| `--color-text` | `#0F172A` | Body and headings | about 16:1 (AAA) |
| `--color-text-muted` | `#475569` | Secondary text, labels | about 7.5:1 (AA) |
| `--color-brand` | `#0B2A4A` | Brand surfaces, top bar (white text on it) | white text about 13:1 |
| `--color-primary` | `#1D4ED8` | Primary actions, links | about 6.3:1 (AA) |
| `--color-primary-hover` | `#1E40AF` | Hover/active for primary | n/a |
| `--color-accent` | `#0D9488` | Live/active signal (the control-plane pill), fills and indicators | fill with white text, large only |
| `--color-success` | `#15803D` | Allowed, healthy, passed | white text about 4.8:1 (AA) |
| `--color-warning` | `#B45309` | Degraded, quarantined, caution | white text AA |
| `--color-danger` | `#B91C1C` | Blocked, halted, failed | white text about 5.9:1 (AA) |

Dark mode: `--color-bg #0B1220`, `--color-surface #111A2E`, `--color-border #1E293B`,
`--color-text #E2E8F0`, `--color-text-muted #94A3B8`. Keep the same semantic names.

Pillar wayfinding (a subtle tint for the active tab underline or a pillar icon only, never large fills):
Harbour `#2563EB`, Lighthouse `#0D9488`, Navigator `#4F46E5`.

Color rules:
- Color carries meaning, it is not decoration. Green means allowed or healthy, amber means caution or
  quarantined, red means blocked or halted. Match these to the control-plane states (allow, quarantine,
  block, halt) so the UI mirrors Lighthouse.
- `--color-accent` (teal) is for active/live indicators and fills with white text, not for small text on
  white (it fails AA there). Reserve it so "live" always reads as one thing.
- Never signal with color alone. Pair it with an icon, a label, or text (color-blind users and WCAG 1.4.1).

### Type, spacing, shape, motion

- Type: Inter (or the system UI stack). Scale 12 / 14 / 16 / 20 / 24 / 30 / 36. Body 16 at line-height
  1.5. Weights 400, 500, 600, 700. Use `tabular-nums` for money and metrics so columns align.
- Spacing: a 4px base scale (4, 8, 12, 16, 24, 32, 48, 64). Do not invent in-between values.
- Radius: 6 (controls), 10 (cards), 16 (modals), full (pills). Elevation: two soft shadow levels, no more.
- Motion: 150 to 200ms, ease-out, for state and hover only. Honor `prefers-reduced-motion` and drop
  non-essential animation when it is set.

## 5. Accessibility (non-negotiable, WCAG 2.2 AA)

- Contrast: at least 4.5:1 for normal text, 3:1 for large text (about 24px or 19px bold) and for UI
  component and graphical boundaries. The palette above is chosen to pass; keep it that way when you add
  colors.
- Target size: interactive targets at least 24x24 CSS px (WCAG 2.2), 44x44 preferred on touch.
- Keyboard: everything works without a mouse. Visible `focus-visible` rings, logical tab order, no traps.
- Semantics first: real `button`, `a`, `nav`, `label`, `table`. Add ARIA only to fill a gap, never to
  paper over a wrong element. Every input has a programmatic label.
- Respect `prefers-reduced-motion` and `prefers-color-scheme`.
- The design system passes WCAG only after a manual pass: tab through it and run a screen reader on the
  flagship flow (the Navigator ask) before calling it done.

## 6. Performance

- Server Components and streaming first; code-split heavy client islands; lazy-load what is below the fold.
- Avoid request waterfalls: fetch in parallel, co-locate data with the route that needs it.
- Set a budget (keep the first-load client JS small) and profile with the React DevTools Profiler when a
  view feels slow. Optimize what you measured, not what you guessed.
- Use `next/image` for images and `next/font` for fonts.

## 7. Consistency and craft (engineering manager)

- Reuse before you build. Check for an existing component or token first; a second nearly-identical button
  is a bug.
- One accent, lots of whitespace, everything on the grid. Restraint reads as quality.
- Polish the unglamorous states: loading skeletons, empty states with a next action, and human error
  messages (plain, calm, no stack traces, no blame).
- Copy is part of the UI. Short, concrete, in the product's own plain voice. No jargon in button labels.
- Ship light and dark together, and test both.

## Review checklist (apply to every UI diff)

- [ ] Semantic tokens only; no hardcoded hex, and no spacing or type value off the scale.
- [ ] WCAG 2.2 AA: contrast, 24px+ targets, keyboard path, visible focus, labels; color never the only signal.
- [ ] Server Component unless it genuinely needs interactivity.
- [ ] Every pillar call goes through a BFF route handler; no LLM SDK or DB access from the browser.
- [ ] Loading, empty, and error states are all present.
- [ ] Responsive, and correct in both light and dark mode.
- [ ] An existing component or token was reused where one already fit.
- [ ] Cross-pillar types come from `packages/contracts`, not a local redeclaration.

If a box fails, fix the diff. Trust is the product; the UI either earns it or spends it.
