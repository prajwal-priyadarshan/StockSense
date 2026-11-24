import { Link } from "react-router-dom";
import { BlackHole } from "../components/brand/BlackHole";
import { Logo } from "../components/brand/Logo";
import { useActiveSection } from "../lib/useActiveSection";
import "../styles/landing.css";

/**
 * Public marketing/landing page, deliberately outside UI-SPEC.md's scope (§2 excludes a
 * "marketing site" from v1), but built on request. A full-height hero over an animated accretion
 * disk (the product's own metaphor: everything falls into place), then the capabilities, how a
 * forecast is made, and the honest footer.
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

const SECTIONS = ["top", "features", "how"] as const;

const STEPS: string[] = [
  "Live ticks are turned into bars and features across the tracked universe.",
  "A forecasting model issues a distribution per symbol and horizon; it is tracked against baselines and only promoted if it actually calibrates better.",
  "Evidence (price/volume signals, news, filings) updates a belief through likelihood-ratio weighting - not a black-box score.",
  "A Skeptic challenges each belief for weak or contradicted evidence before it is published.",
  "The result is screened, charted, alertable, and explainable in chat - with every number traceable back to the evidence and model run that produced it.",
];

function Arrow() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true" focusable="false">
      <path d="M3 8h10M9 4l4 4-4 4" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function LandingPage() {
  const active = useActiveSection(SECTIONS, "top");
  const link = (id: (typeof SECTIONS)[number], label: string) => (
    <a href={`#${id}`} aria-current={active === id ? "page" : undefined}>
      {label}
    </a>
  );

  return (
    <div className="landing">
      <header className="landing-nav">
        <Link to="/" className="brand" aria-label="StockSense">
          <Logo />
          <span>StockSense</span>
        </Link>
        <nav className="nav-pill" aria-label="Sections">
          {link("top", "Home")}
          {link("features", "Features")}
          {link("how", "How it works")}
        </nav>
        <Link to="/login" className="btn-ghost signin">
          Sign in
        </Link>
      </header>

      <section id="top" className="hero">
        <div className="hero-art">
          <BlackHole centerX={0.66} centerY={0.5} radius={0.21} />
        </div>
        <div className="hero-stars" aria-hidden="true" />
        <div className="hero-copy">
          <a href="#features" className="badge">
            <span className="badge-tag">
              <span className="badge-dot" aria-hidden="true" />
              PAPER
            </span>
            Nifty 50 universe, four horizons
            <Arrow />
          </a>
          <h1>
            Ranges and evidence,
            <br />
            <span className="gradient-text">not confident guesses</span>
          </h1>
          <p className="hero-lede">
            StockSense screens the full Nifty 50 universe, forecasts outcomes as distributions
            instead of single numbers, and shows its work - every belief traces back to the
            evidence that produced it, and every forecast's track record is published, good or bad.
          </p>
          <div className="cta-row">
            <Link to="/login" className="btn-cta">
              Open the dashboard
              <Arrow />
            </Link>
            <a href="#how" className="btn-ghost">
              See how it works
            </a>
          </div>
          <p className="fine">
            Single-user system today. Trading mode is paper-only - no live order has ever been
            placed by this system.
          </p>
        </div>
      </section>

      <section id="features" className="section">
        <p className="eyebrow">What it actually does</p>
        <h2>A trading intelligence system, built on calibrated uncertainty</h2>
        <div className="feature-grid">
          {CAPABILITIES.map((item) => (
            <article key={item.title} className="card feature">
              <p className="eyebrow">{item.phase}</p>
              <h3>{item.title}</h3>
              <p>{item.body}</p>
            </article>
          ))}
        </div>
      </section>

      <section id="how" className="section">
        <p className="eyebrow">The method</p>
        <h2>How a forecast gets made</h2>
        <ol className="steps">
          {STEPS.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
      </section>

      <footer className="landing-footer">
        StockSense is a research and decision-support system. Nothing here is investment advice.
      </footer>
    </div>
  );
}
