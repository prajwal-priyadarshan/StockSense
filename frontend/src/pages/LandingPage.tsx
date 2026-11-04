import { Link } from "react-router-dom";

/**
 * Public marketing/landing page, deliberately outside UI-SPEC.md's scope (§2 excludes a
 * "marketing site" from v1), but built on request. Follows a real-time/operations landing
 * structure: hero with live-system framing, key capabilities, how it works, honest status, CTA.
 *
 * Every claim below describes a capability that actually exists in this codebase today (see the
 * phase docs under docs/PHASE-0*.md for what backs each one) - no invented metrics, no fake
 * testimonials, no pricing. This is a single-user system, not a multi-tenant product yet
 * (docs/MULTI-TENANCY.md), so the page frames it as a trading intelligence system, not a SaaS
 * sales pitch.
 */

const CAPABILITIES: Array<{ title: string; body: string; phase: string }> = [
  {
    title: "Ranges, not single numbers",
    body:
      "Every forecast is a distribution across horizons (nowcast, 1d, 5d, 20d), shown as an 80% range and a three-way scenario split - re-rate, range, de-rate - never a bare point prediction.",
    phase: "Uncertainty core",
  },
  {
    title: "Evidence-weighted beliefs",
    body:
      "A belief engine combines price/volume signals, news and filings extraction, and other evidence sources through likelihood-ratio updates, reliability weighting, and temporal decay - with a Skeptic that actively challenges weak evidence before it moves a belief.",
    phase: "Belief layer",
  },
  {
    title: "Full-universe screener",
    body:
      "Scans the entire tracked universe (currently Nifty 50) every session, not just a hand-picked watchlist, and screens for the biggest belief shifts, unusual activity for the current regime, and evidence-versus-trend conflicts.",
    phase: "Real-time data",
  },
  {
    title: "Calibration, shown honestly",
    body:
      "Coverage and CRPS are tracked against baselines and published even when they're mediocre - a core design rule is that poor calibration is displayed as prominently as good calibration, not hidden.",
    phase: "Uncertainty core",
  },
  {
    title: "Chat grounded in stored evidence",
    body:
      "Ask about any symbol and get answers with inline citation markers back to the exact evidence that produced them - guardrails reject unverified quotes and recommendation language rather than letting a model free-associate.",
    phase: "Agents & chat",
  },
  {
    title: "Deep analysis on demand",
    body:
      "A multi-stage workflow (Conductor, Analyst, Skeptic review, Narrator) runs on Temporal and streams its progress live, producing a snapshot-dated report rather than a one-shot answer.",
    phase: "Alerts & deep analysis",
  },
  {
    title: "Rule-based alerts",
    body:
      "Define threshold rules on belief changes and get notified once per crossing, with cooldowns so the same event doesn't re-fire - every rule is visible and editable, not a black box.",
    phase: "Alerts & deep analysis",
  },
  {
    title: "Paper trading with real guardrails",
    body:
      "A full risk engine (Risk Warden), approval workflow, simulated broker with slippage and partial fills, and a kill switch - proven in paper mode before any question of live trading is even on the table.",
    phase: "Risk, OMS & paper trading",
  },
];

export function LandingPage() {
  return (
    <div style={{ minHeight: "100%", background: "var(--bg)", color: "var(--text)" }}>
      <header
        style={{
          borderBottom: "var(--border-w) solid var(--border)",
          padding: "var(--s-4) var(--s-5)",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          maxWidth: "var(--max-content)",
          margin: "0 auto",
        }}
      >
        <strong style={{ fontSize: "var(--fs-lg)" }}>StockSense</strong>
        <Link
          to="/login"
          style={{
            color: "var(--accent)",
            fontSize: "var(--fs-md)",
            textDecoration: "none",
            border: "var(--border-w) solid var(--border-strong)",
            borderRadius: "var(--radius)",
            padding: "var(--s-2) var(--s-4)",
          }}
        >
          Sign in
        </Link>
      </header>

      <section
        style={{
          maxWidth: "var(--max-content)",
          margin: "0 auto",
          padding: "var(--s-7) var(--s-5) var(--s-6)",
        }}
      >
        <p
          style={{
            color: "var(--text-muted)",
            fontSize: "var(--fs-sm)",
            textTransform: "uppercase",
            letterSpacing: "0.06em",
            marginBottom: "var(--s-3)",
          }}
        >
          A trading intelligence system, built on calibrated uncertainty
        </p>
        <h1
          style={{
            fontSize: "var(--fs-2xl)",
            lineHeight: "var(--lh-tight)",
            margin: 0,
            maxWidth: "28ch",
          }}
        >
          Ranges and evidence, not confident guesses
        </h1>
        <p
          style={{
            color: "var(--text-muted)",
            fontSize: "var(--fs-lg)",
            maxWidth: "60ch",
            marginTop: "var(--s-4)",
            lineHeight: "var(--lh-normal)",
          }}
        >
          StockSense screens the full Nifty 50 universe, forecasts outcomes as distributions
          instead of single numbers, and shows its work - every belief traces back to the
          evidence that produced it, and every forecast's track record is published, good or bad.
        </p>
        <div style={{ marginTop: "var(--s-5)", display: "flex", gap: "var(--s-3)" }}>
          <Link
            to="/login"
            style={{
              background: "var(--accent)",
              color: "var(--bg)",
              fontWeight: 600,
              textDecoration: "none",
              borderRadius: "var(--radius)",
              padding: "var(--s-3) var(--s-5)",
              fontSize: "var(--fs-md)",
            }}
          >
            Open the dashboard
          </Link>
        </div>
        <p style={{ color: "var(--text-faint)", fontSize: "var(--fs-xs)", marginTop: "var(--s-4)" }}>
          Single-user system today. Trading mode is paper-only - no live order has ever been
          placed by this system.
        </p>
      </section>

      <section
        style={{
          maxWidth: "var(--max-content)",
          margin: "0 auto",
          padding: "0 var(--s-5) var(--s-7)",
        }}
      >
        <h2 style={{ fontSize: "var(--fs-xl)", marginBottom: "var(--s-5)" }}>What it actually does</h2>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))",
            gap: "var(--s-4)",
          }}
        >
          {CAPABILITIES.map((item) => (
            <article
              key={item.title}
              style={{
                border: "var(--border-w) solid var(--border)",
                borderRadius: "var(--radius)",
                background: "var(--bg-subtle)",
                padding: "var(--s-4)",
              }}
            >
              <p
                style={{
                  color: "var(--text-faint)",
                  fontSize: "var(--fs-xs)",
                  textTransform: "uppercase",
                  letterSpacing: "0.04em",
                  margin: "0 0 var(--s-2)",
                }}
              >
                {item.phase}
              </p>
              <h3 style={{ fontSize: "var(--fs-lg)", margin: "0 0 var(--s-2)" }}>{item.title}</h3>
              <p style={{ color: "var(--text-muted)", fontSize: "var(--fs-md)", lineHeight: "var(--lh-normal)", margin: 0 }}>
                {item.body}
              </p>
            </article>
          ))}
        </div>
      </section>

      <section
        style={{
          maxWidth: "var(--max-content)",
          margin: "0 auto",
          padding: "0 var(--s-5) var(--s-7)",
        }}
      >
        <h2 style={{ fontSize: "var(--fs-xl)", marginBottom: "var(--s-4)" }}>How a forecast gets made</h2>
        <ol
          style={{
            color: "var(--text-muted)",
            fontSize: "var(--fs-md)",
            lineHeight: "var(--lh-normal)",
            paddingLeft: "var(--s-5)",
            display: "grid",
            gap: "var(--s-3)",
            maxWidth: "70ch",
          }}
        >
          <li>Live ticks are turned into bars and features across the tracked universe.</li>
          <li>
            A forecasting model issues a distribution per symbol and horizon; it is tracked
            against baselines and only promoted if it actually calibrates better.
          </li>
          <li>
            Evidence (price/volume signals, news, filings) updates a belief through
            likelihood-ratio weighting - not a black-box score.
          </li>
          <li>
            A Skeptic challenges each belief for weak or contradicted evidence before it is
            published.
          </li>
          <li>
            The result is screened, charted, alertable, and explainable in chat - with every
            number traceable back to the evidence and model run that produced it.
          </li>
        </ol>
      </section>

      <footer
        style={{
          borderTop: "var(--border-w) solid var(--border)",
          padding: "var(--s-5)",
          textAlign: "center",
          color: "var(--text-faint)",
          fontSize: "var(--fs-xs)",
        }}
      >
        StockSense is a research and decision-support system. Nothing here is investment advice.
      </footer>
    </div>
  );
}
