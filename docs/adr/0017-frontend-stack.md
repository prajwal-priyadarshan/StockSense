# ADR 0017: Frontend stack

Status: proposed (records what `frontend/` already uses; accept to ratify)
Date: 2026-11-16

Context: `docs/UI-SPEC.md` §3 recommended a stack. The frontend was built to it.

Decision: **React 19 with TypeScript, Vite, React Router, TanStack Query, plain CSS with custom properties
in `tokens.css`, Vitest and Testing Library.** No CSS framework, component library, state library or
server-side rendering: the product is an authenticated dashboard where SEO and first paint do not justify SSR.

Open items that this ADR commits to: API types are to be generated from the backend OpenAPI schema (they are
hand-written today, which the spec forbids; REMAINING-WORK J-19), and Playwright covers two or three critical
flows (not yet added).

Alternatives considered: Svelte or Vue (nothing in the spec depends on React); Next.js (SSR not needed).

Consequences: Real-time updates must go through the query cache, never component state.
