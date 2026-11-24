# StockSense — UI Specification (Minimal)

| Field | Value |
|--------------|-------------------------------------------------------------------------|
| Document     | UI specification |
| Status       | Draft |
| Last updated | 2026-10-06 |
| Design intent | **Deliberately minimal.** Plain, dense, typographic. To be enhanced later. |
| Related      | [`PRD.md`](PRD.md) §10, [`TRD.md`](TRD.md) §7, [`FOLDER-STRUCTURE.md`](FOLDER-STRUCTURE.md) §7 |

This specification describes a UI that is **complete but plain**. Every screen the product needs
exists, every state is handled, and nothing is decorated. The goal is a frontend that is correct,
fast to build, and easy to redesign — not one that looks finished.

A note on why minimal is the right call here and not laziness: this product's value is in
calibrated numbers and traceable evidence. A heavy visual layer would obscure what matters, cost
weeks, and be thrown away once the data design settles. So the rule is **information first,
chrome never**.

---

## Contents

1. [Design principles](#1-design-principles)
2. [What is deliberately excluded](#2-what-is-deliberately-excluded)
3. [Stack](#3-stack)
4. [Design tokens](#4-design-tokens)
5. [Layout](#5-layout)
6. [Pages](#6-pages)
7. [Components](#7-components)
8. [State handling](#8-state-handling)
9. [Real-time behaviour](#9-real-time-behaviour)
10. [Number and time formatting](#10-number-and-time-formatting)
11. [Accessibility](#11-accessibility)
12. [Responsive behaviour](#12-responsive-behaviour)
13. [Error and empty copy](#13-error-and-empty-copy)
14. [Build order by phase](#14-build-order-by-phase)
15. [Enhancement hooks](#15-enhancement-hooks)

---

## 1. Design principles

| # | Principle | What it means concretely |
|---|-----------------------------------|------------------------------------------------------------------------------|
| 1 | **Uncertainty before direction** | A range or probability appears before any word like "bullish". A single number never appears without its interval |
| 2 | **Freshness is always visible** | Every panel carries an "as of" time. Stale data is visibly marked, never silently shown |
| 3 | **Evidence is one click away** | Every number links to what produced it |
| 4 | **"No edge" is a first-class state** | Rendered as plain text in the normal colour, never greyed out, hidden or recoloured as neutral-positive |
| 5 | **Quiet by default** | No animation except a 150 ms fade on value change. No sounds. No badges competing for attention |
| 6 | **Dense, not cramped** | Tables over cards. Small type, generous line height, aligned numerals |
| 7 | **Monochrome plus one accent** | Colour carries meaning (up, down, warning, stale) and nothing else |
| 8 | **Nothing irreversible without a dialog** | Approvals, kill switch, broker disconnect, deletion each require a typed or explicit confirmation |
| 9 | **The UI never computes** | No client-side maths beyond formatting. If a number is needed, the API provides it |
| 10 | **Honest about itself** | Poor calibration is displayed as prominently as good calibration |

## 2. What is deliberately excluded

Listing these prevents well-meaning scope creep, and each is a candidate for the later enhancement
pass.

| Excluded | Why |
|---|---|
| A design system or component library beyond primitives | Would be replaced in the enhancement pass |
| Charting library | Sparklines and bars are inline SVG; a real charting layer comes later |
| Dark and light theming as a user setting | One dark theme ("Nova"); a light variant exists under `data-theme="light"` but there is no toggle |
| Drag-and-drop layouts, customisable dashboards | Complexity with no analytical value yet |
| Marketing site, pricing page, onboarding tour | Not needed until launch |
| Skeleton shimmer; motion beyond the landing page's swirl and short state transitions | Static placeholders are clearer and cheaper. The swirl is decoration, pauses in a hidden tab, and paints one still frame under `prefers-reduced-motion` |
| Icons beyond a dozen inline SVGs | Typography carries the structure |
| Mobile-native apps | The web app is responsive; native comes later if ever |
| Rich text, emoji, avatars | Not a social product |
| Client-side state libraries beyond a query cache | The server is the state |

## 3. Stack

**[DECISION]** ADR-0017. The recommendation, with the reasoning stated so it can be argued with:

| Choice | Recommendation | Why |
|---|---|---|
| Framework | React with TypeScript | Largest hiring and library pool; the team already writes typed code |
| Build | Vite | Fast, minimal configuration |
| Routing | React Router | Sufficient; no need for a meta-framework |
| Data fetching | TanStack Query | Caching, retries and staleness are exactly this app's problems |
| Styling | Plain CSS with custom properties in one `tokens.css` | No build-time styling dependency; trivially replaceable later |
| Types | Generated from the backend OpenAPI schema | Hand-written API types drift |
| Testing | Vitest and Testing Library, plus Playwright for two or three critical flows | Proportionate |

Explicitly not chosen now: a CSS framework, a component library, a state-management library, or
server-side rendering. The app is an authenticated dashboard, so SEO and first-paint cost do not
justify SSR.

If the implementer prefers Svelte or Vue, nothing in this specification depends on React. What does
matter: TypeScript, generated API types, a query cache with explicit staleness, and one file of
design tokens.

## 4. Design tokens

The entire design system, in the "Nova" theme: near-black surfaces, warm white text, one amber
accent that carries the brand glow, translucent glass panels, and pill-shaped controls.
`frontend/src/styles/tokens.css`:

```css
:root {
  /* Surfaces and text. Warm neutrals, never pure white on pure black. */
  --bg:            #050506;
  --bg-subtle:     rgba(255, 255, 255, 0.035);   /* glass panel */
  --bg-inset:      rgba(255, 255, 255, 0.06);    /* hover, selected, loading block */
  --bg-solid:      #0d0c0b;                      /* where a panel must be opaque (menus, dialogs) */
  --border:        rgba(255, 255, 255, 0.08);
  --border-strong: rgba(255, 255, 255, 0.16);
  --text:          #f6efe6;
  --text-muted:    #a8a096;
  --text-faint:    #6e675f;

  /* Meaning: colour that carries information. Amber is the brand and the only accent. */
  --up:      #62d394;   /* price or probability up */
  --down:    #ff7a6b;   /* price or probability down */
  --warn:    #ffb454;   /* stale, degraded, quota */
  --accent:  #ffa94d;   /* links, focus, the active state */

  /* The accretion-disk ramp, hot core to cool rim. Used by the hero swirl and the gradient text. */
  --glow-1: #fff1d6;
  --glow-2: #ffc880;
  --glow-3: #ff9d4a;
  --glow-4: #e8641f;
  --glow-5: #8f2f0a;
  --accent-gradient: linear-gradient(100deg, var(--glow-1) 0%, var(--glow-2) 35%, var(--glow-3) 100%);

  /* The cream call-to-action */
  --cta-bg:   linear-gradient(180deg, #fff6e6 0%, #f3dfbf 100%);
  --cta-text: #1b150d;

  /* Type. Headlines are light and tightly tracked; numbers are mono with tabular figures. */
  --font-sans: "Inter", ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  --font-mono: ui-monospace, "SF Mono", "Cascadia Mono", Menlo, monospace;
  --fs-xs: 11px;  --fs-sm: 12px;  --fs-md: 14px;
  --fs-lg: 17px;  --fs-xl: 24px;  --fs-2xl: 32px;  --fs-hero: clamp(38px, 5vw, 72px);
  --lh-tight: 1.1; --lh-normal: 1.55;
  --tracking-tight: -0.03em;

  /* Space: a 4px scale, nothing between */
  --s-1: 4px; --s-2: 8px; --s-3: 12px; --s-4: 16px;
  --s-5: 24px; --s-6: 32px; --s-7: 48px; --s-8: 72px;

  /* Shape. Controls are pills, panels are softly rounded. */
  --radius:      12px;
  --radius-lg:   20px;
  --radius-pill: 999px;
  --border-w: 1px;
  --transition: 180ms ease-out;
  --max-content: 1400px;
  --shadow-glow: 0 0 0 1px var(--border), 0 10px 40px -12px rgba(255, 140, 60, 0.18);
}

/* The Nova theme is dark. A light variant is kept for anyone who sets data-theme="light". */
:root[data-theme="light"] {
  --bg:            #ffffff;
  --bg-subtle:     #f7f7f8;
  --bg-inset:      #efeff1;
  --bg-solid:      #ffffff;
  --border:        #e2e2e5;
  --border-strong: #c9c9ce;
  --text:          #16161a;
  --text-muted:    #6b6b73;
  --text-faint:    #9a9aa2;
  --up:     #15803d;
  --down:   #b91c1c;
  --warn:   #a16207;
  --accent: #b45309;
  --cta-text: #1b150d;
}
```

Rules: body text is `--fs-md`; every number uses `--font-mono` with `font-variant-numeric:
tabular-nums` so columns align and digits do not jitter as they update; amber (`--accent`) is the
only decorative colour, and `--up`, `--down` and `--warn` keep their meanings and are never reused
for decoration; controls (buttons, search, badges, tabs) are pills (`--radius-pill`), panels and
tables are rounded glass (`--radius-lg`); gradients and glow are limited to the accent headline,
the cream call to action and the landing swirl; one border weight; the base font size is never
below 11 px.

## 5. Layout

```
┌─────────────────────────────────────────────────────────────────────────┐
│ ◐ StockSense    ( Dashboard  Chat  Alerts  Calibration  Trading  Settings )   NIFTY open 15:12 IST  ● live  PAPER  [Sign out] │  top bar, sticky
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│   page content, max-width 1400px, 32px gutter (16px on a phone)          │
│                                                                         │
├─────────────────────────────────────────────────────────────────────────┤
│ chat turns left today: 42 of 50              Research and decision support. Not investment advice. │
└─────────────────────────────────────────────────────────────────────────┘
```

The top bar always shows four things: the workspace, market status with the current IST time, feed
status as a coloured dot with a text label, and the trading mode (`PAPER` or `LIVE`). The pages
are a centred pill of links with the current page marked (`aria-current="page"`). Below 1280 px
the bar becomes two rows (brand and status, then the pill, which scrolls sideways); below 560 px
the brand shrinks to its mark. The chat quota sits in the page foot.

The public landing page (outside the signed-in layout) is a full-height hero over an animated
accretion disk, then the capabilities and the method. It has its own pill navigation that follows
the section being read.

## 6. Pages

### 6.1 Login and Register

Single-column, 360 px, centred. Email and password, one submit button, one link to the other page.
Register additionally takes a workspace name, defaulted from the email. No social sign-in, no
marketing copy. Errors appear inline above the button in `--down`.

### 6.2 Onboarding

Shown once, after the first login. Three steps, skippable, on one page rather than a wizard:

1. **Add symbols** — a search field and a "start with Nifty 50" button.
2. **Connect a broker** *(optional)* — explains plainly that connecting enables live ticks and
   portfolio awareness, that credentials are encrypted, that trading stays off, and that it can be
   disconnected at any time.
3. **Go to dashboard.**

The page must be usable and genuinely informative with step 2 skipped (PRD AC0.8).

### 6.3 Dashboard

One table, full width, one row per watchlist symbol. This is the product's home and it is
deliberately a table.

| Column | Content |
|---|---|
| Symbol | Ticker, with the company name beneath in `--text-muted` |
| Last | LTP, monospace, with a 150 ms fade on change |
| Change | Absolute and percent, coloured `--up` or `--down` |
| Regime | A chip: Calm, Trending or Stressed, with probability |
| 5 d view | A three-segment horizontal bar for the scenario probabilities, no legend — a tooltip and the stock page explain it |
| 80% range | Text: `−6.1% … +8.4%` |
| Status | Blank normally; `no edge`, `stale` or `challenged` when they apply |
| Updated | Relative age, for example `4s` |

Below the table, three screener panels stacked on mobile and side by side on desktop: biggest belief
shifts, unusual activity for the regime, evidence-versus-trend conflicts. Each is a short list of
symbol, one number, and a one-line reason. Each panel header shows its "as of" time.

Interactions: click a row to open the stock page, type `/` to focus the symbol search, press `g d`
to return to the dashboard. The whole table remains readable with zero beliefs computed, which is
the state during Phases 02 and 03.

### 6.4 Stock page

A header with symbol, name, LTP, change, regime chip and feed status. Then four stacked sections in
this order, because the order is the argument:

1. **Belief.** One row per horizon (nowcast, 1 d, 5 d, 20 d): the scenario bar, the 80% range, a
   confidence label, and the no-edge badge with its reasons when it applies. Clicking a horizon
   expands the quantile table (q05 to q95).
2. **Evidence.** A table: time, source, claim, direction, strength, corroboration, half-life,
   effective weight. Clicking a row opens a drawer with the quoted span, a link to the raw document,
   the falsifier, and the cluster it belongs to.
3. **Challenges.** A list of active Skeptic objections with check name, severity, effect and
   rationale. Resolved challenges are collapsed by default.
4. **Track record.** Coverage and CRPS for this symbol against baselines, with the sample size
   stated. If the sample is too small to be meaningful, the page says so instead of drawing a chart.

A "Run deep analysis" button streams stage progress inline as plain text lines, with a running
cost if the tenant can see costs. The narrative appears at the top once ready, with its snapshot ID
and age.

### 6.5 Chat

Two panes on desktop, one on mobile. The thread is on the left: user messages right-aligned and
plain, answers left-aligned with inline citation markers `[1]` that scroll the right pane to the
cited evidence. Tokens stream in. The composer is a single growing textarea; Enter sends, Shift and
Enter make a newline.

Every answer footer carries: the snapshot age, the model used, and the disclaimer when a
recommendation is implied. When the tenant's chat quota is exhausted the composer is disabled with
a message naming the quota and its reset time — never a generic error.

### 6.6 Alerts

Two tabs. **Notifications**: a list of time, severity, symbol, summary, and a link to the causing
belief change; unread rows carry a left border in `--accent`; a "mark all read" action.
**Rules**: a table of rules with an enable toggle, and a form to add one. The form is a plain set of
selects rather than a DSL editor: scope, condition, threshold, horizon, cooldown, severity. The
generated rule is shown as a sentence before saving ("Alert me when de-rating probability for any
holding rises above 40% over 5 days, at most once per hour").

### 6.7 Calibration

The page that proves the product is honest, so it must be plain and complete. A horizon selector,
then: a reliability diagram as inline SVG, an interval coverage table (nominal against observed,
with sample sizes), CRPS and Brier against baselines, and a breakdown by regime and by evidence
source. Every figure states its window and its sample size. Where a sample is too small, the cell
reads `n too small` rather than showing a number.

### 6.8 Proposals and Orders

**Proposals** is a list of approval cards. Each card shows side, symbol, quantity, order type and
limit, the belief that triggered it, the evidence IDs, the Skeptic challenges, every risk check
with its observed value and limit, the expected outcome range, and an expiry countdown. Two buttons:
Approve and Reject. Approve opens a confirmation dialog restating size and limit; in `LIVE` mode it
requires typing the symbol.

**Orders** is a table with state history, expandable to show every transition with its reason and
actor. A persistent kill-switch control sits at the top of both pages: a plain button, red only when
armed, with a confirmation dialog, showing who toggled it last and when.

### 6.9 Settings

Six plain forms, one per tab: **Workspace** (name, timezone display, delete), **Members** (list,
invite, role change), **Broker** (connect, status, last used, disconnect), **Trading** (enablement,
risk limits with platform maxima shown beside each field, kill switch), **Usage** (quota state, LLM
cost for the period, request counts), **Data** (export with a download link, deletion with the
retention window stated and a typed confirmation).

The Trading tab opens with trading disabled and a short, unexcited explanation of what enabling it
means, including that every order still needs approval.

### 6.10 Admin (platform roles only)

A separate route, not linked from the tenant navigation. Tenant list with plan, status and usage;
suspend and unsuspend with a reason; quota override; support-session request; platform kill switch;
dependency health. Visually identical to the rest — no special admin styling, because a distinct
look encourages treating it as a sandbox.

## 7. Components

### Primitives

`Button` (default, quiet, danger; one size), `Input`, `Select`, `Textarea`, `Toggle`, `Dialog`
(focus-trapped, Escape closes unless it is a confirmation), `Drawer` (right side, for evidence
detail), `Table` (sticky header, zebra-free, right-aligned numerics), `Tabs`, `Tooltip` (text only),
`Toast` (bottom-left, auto-dismiss at 4 s, never for errors that need action).

### Data components

| Component | Renders |
|---|---|
| `ScenarioBar` | Three stacked segments summing to 100%, labelled on hover, with a text fallback `42 / 38 / 20` for screen readers |
| `RangeBar` | A horizontal interval with a centre marker, and the numeric range always shown as text beside it |
| `RegimeChip` | `Calm 0.72` — text and a border, no fill |
| `Sparkline` | Inline SVG, 60 px wide, no axes, with the current value as text beside it |
| `QuantileTable` | q05 to q95 as a compact two-column table |
| `EvidenceRow` | One evidence item, click to open the drawer |
| `RiskCheckList` | Rule, observed, limit, pass or fail |
| `AgeLabel` | `4s`, `2m`, `1h`, turning `--warn` past the staleness threshold for that data type |

Every data component must render correctly from an empty or partial API response, because during
Phases 02 to 04 most of them will have nothing to show.

## 8. State handling

Every data surface handles all seven states. This table is the component checklist.

| State | Rendering |
|---|---|
| **Loading, first time** | A static placeholder block in `--bg-inset` at the final size. No shimmer |
| **Loading, refresh** | Keep showing the old value; the `AgeLabel` keeps counting up. Never blank an existing number |
| **Empty** | One sentence saying what is missing and the single action that fixes it |
| **Stale** | The value stays visible, the age label turns `--warn`, and a `stale` marker appears. The threshold differs per data type and comes from the API, not the client |
| **Not computed yet** | `—` with a tooltip explaining which phase or prerequisite provides it. Honest about the system being incomplete |
| **No edge** | The words `no edge` in normal text with the reasons listed beneath. Not greyed, not a warning colour |
| **Error** | An inline message with the problem detail from the API and a retry button. Never a toast for something that blocks the page |
| **Quota exceeded** | A banner naming the quota, the limit, and the reset time, with the affected control disabled |
| **Disconnected** | The top-bar dot turns `--warn`, a banner reads "reconnecting", and values keep their last known age |
| **Suspended tenant** | A full-page message with the reason and a support contact. No partial app |

## 9. Real-time behaviour

- One WebSocket per tab, opened after the first snapshot load, subscribing to the symbols currently
  visible plus the implicit `alerts` and `orders` channels.
- Every message carries `seq`. A gap in `seq` triggers a full snapshot re-fetch rather than an
  attempt to patch — the server tells the client this with `resync_required`.
- Updates are applied to a query cache, never to component state directly, so a route change does
  not lose data.
- The client subscribes only to what is on screen. Scrolling a long table unsubscribes rows that
  leave the viewport, because subscriptions cost the tenant quota.
- Reconnection uses exponential backoff with jitter, capped at 30 s, and resumes with `last_seq`.
- When the tab is hidden for more than 60 s, the socket closes; on focus it reopens and re-fetches
  the snapshot. This matters for a page left open overnight.
- Value changes fade over 150 ms. There is no flash-green, flash-red animation: it is noisy and, on
  a page of fifty rows, unreadable.

## 10. Number and time formatting

| Kind | Rule | Example |
|---|---|---|
| Price | Two decimals, Indian digit grouping | `1,46,230.50` |
| Change | Signed, two decimals, with percent in parentheses | `−12.40 (−0.84%)` |
| Probability | Percent, no decimal, except below 1% | `42%`, `0.4%` |
| Return range | Signed percents with one decimal, separated by an ellipsis | `−6.1% … +8.4%` |
| Quantity | Integer with grouping | `1,250` |
| Money | `₹` prefix, no decimals above ₹1,000 | `₹1,46,230` |
| Timestamp | IST, 24-hour | `15:12:04 IST` |
| Date | `06 Oct 2026` | |
| Age | Relative, one unit | `4s`, `12m`, `3h`, `2d` |
| Missing | `—` never `0`, `null` or `N/A` | |
| Sample size | Always shown beside a statistic | `coverage 79% (n=142)` |

All timestamps arrive as UTC and are converted for display only. The display timezone is IST
regardless of the browser's locale, because the market is Indian — though the setting exists for a
future user preference.

## 11. Accessibility

Not optional, and cheap at this level of plainness.

- Every interactive element is keyboard reachable in a logical order, with a visible focus ring in
  `--accent` at 2 px.
- Colour never carries meaning alone: up and down also carry a sign, no-edge is text, stale is a
  word.
- Text contrast meets WCAG AA (4.5:1 for body, 3:1 for large text) in both schemes. The token values
  above were chosen for this and must be re-checked if they change.
- `ScenarioBar`, `RangeBar` and `Sparkline` each expose a text alternative with the same numbers.
- Streaming chat answers use an `aria-live="polite"` region; token-by-token announcement is
  suppressed, and the complete answer is announced once.
- Dialogs trap focus, restore it on close, and are labelled.
- Tables use real `<table>` markup with `<th scope>`, so screen readers and copy-paste both work.
- The app is usable at 200% browser zoom without horizontal scrolling.
- `prefers-reduced-motion` removes the 150 ms fade.

## 12. Responsive behaviour

| Width | Layout |
|---|---|
| ≥ 1280 px | Full: a one-row top bar (brand, page pill, status), the dashboard table with every column |
| 560–1279 px | The top bar becomes two rows: brand and status, then the page pill, which scrolls sideways. Tables scroll sideways inside their glass panel |
| < 560 px | The brand shrinks to its mark so the status and sign out fit. Chat becomes a single pane, and its starter questions stack. Approval cards remain full detail: this is a confirmation surface and must not be abridged |
| Not built | One card per symbol below 768 px (the dashboard table scrolls inside its panel instead); citations opening a sheet |

There is a 16 px gutter on a phone (32 px on a desktop) and no horizontal page scroll at any width.

## 13. Error and empty copy

Copy is part of the specification, because vague copy is how a plain UI becomes a confusing one.
Every message must say what happened, why, and what to do.

| Situation | Copy |
|---|---|
| No symbols watched | "No symbols yet. Add one to see live prices and beliefs." |
| Beliefs not available | "Beliefs are not available yet. They arrive once the forecasting layer is running." |
| Market closed | "Market closed. Showing the last close from 06 Oct, 15:30 IST." |
| Feed down | "Live prices are unavailable. Reconnecting. Values are from HH:MM:SS IST." |
| No edge | "No edge. The widest scenario is 38%, below the 45% threshold, and one high-severity challenge is unresolved." |
| Chat quota exhausted | "You have used all 50 chat turns for today. This resets at 00:00 IST." |
| Trading disabled | "Trading is off for this workspace. Enabling it needs a connected broker with order permissions, and every order will still need your approval." |
| Proposal expired | "This proposal expired at 14:32 IST and cannot be approved. Expired proposals are never executed later." |
| Cross-tenant 404 | "Not found." (nothing more — see PRD AC0.3) |
| Suspended | "This workspace is suspended: <reason>. Your data is safe. Contact support to restore access." |
| Unexpected error | "Something failed on our side. Request ID <id>. Retrying will not duplicate anything." |

Tone rules: no exclamation marks, no apologies beyond the single "failed on our side", no blaming
the user, no fake cheerfulness, and never "Oops".

## 14. Build order by phase

| Phase | Frontend work |
|:-:|---|
| 02 | `frontend` shell: Vite, router, API client, generated types, token file, `AppShell`, Login, Register, Dashboard with prices only, top-bar market and feed status. The existing `dev-dashboard` is kept for feed debugging |
| 03 | Calibration page (read-only, from the walk-forward report), `—` placeholders for beliefs |
| 04 | Dashboard scenario bars and ranges, Stock page with belief, evidence drawer, challenges, track record, screener panels |
| 05 | Chat with streaming, citations, evidence drawer reuse, quota banner |
| 06 | Alerts: notifications and the rule builder; deep-analysis progress streaming; onboarding page |
| 07 | Proposals, Orders, kill switch, Settings → Trading |
| 08 | Settings → Members, Usage, Data; Admin route; `LIVE` mode indicators and the typed confirmation |

Each phase's frontend work is part of that phase's acceptance criteria, not a separate project.

## 15. Enhancement hooks

Decisions made now so that the later redesign is a replacement rather than a rewrite:

1. **All styling flows through `tokens.css`.** Changing the token values restyles the product. No
   component hard-codes a colour, size or spacing value.
2. **No component contains business logic.** Every number arrives formatted-ready from the API
   layer, so components can be swapped freely.
3. **API types are generated.** A redesign cannot drift from the contract.
4. **Every data component has a documented props interface and renders from an empty response.** A
   replacement component has a clear target to satisfy.
5. **Routes and page responsibilities are fixed** by §6. A redesign changes how a page looks, not
   what it is for.
6. **State handling lives in `components/state/`.** The eight states in §8 are implemented once and
   reused, so a redesign inherits correct behaviour rather than reimplementing it.
7. **Copy lives in one module**, so tone can be revised, and later translated, without touching
   components.

When the enhancement pass comes, the likely order is: a real charting layer for calibration and
price history, then a considered type scale and spacing rhythm, then density options, then
motion — and a visual designer should be given this document, since what is deliberately plain
here is not the same as what is wrong.
