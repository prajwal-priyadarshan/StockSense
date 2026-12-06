import type { MouseEvent } from "react";
import { Link } from "react-router-dom";
import { BlackHole } from "../components/brand/BlackHole";
import { Logo } from "../components/brand/Logo";
import { CountUp } from "../components/landing/CountUp";
import { ForecastPreview } from "../components/landing/ForecastPreview";
import { ICONS } from "../components/landing/icons";
import { Reveal } from "../components/landing/Reveal";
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
 * (docs/MULTI-TENANCY.md), so the page frames it as a multi-agent analysis system, not a SaaS
 * sales pitch. It analyses only and places no orders.
 */

const CAPABILITIES: Array<{ title: string; body: string; phase: string; icon: keyof typeof ICONS }> = [
  {
    title: "Ranges, not single numbers",
    icon: "range",
    body:
      "Every forecast is a distribution across horizons (nowcast, 1d, 5d, 20d), shown as an 80% range and a three-way scenario split - re-rate, range, de-rate - never a bare point prediction.",
    phase: "Uncertainty core",
  },
  {
    title: "Evidence-weighted beliefs",
    icon: "belief",
    body:
      "A belief engine combines price/volume signals, news and filings extraction, and other evidence sources through likelihood-ratio updates, reliability weighting, and temporal decay - with a Skeptic that actively challenges weak evidence before it moves a belief.",
    phase: "Belief layer",
  },
  {
    title: "Full-universe screener",
    icon: "screen",
    body:
      "Scans the entire tracked universe (currently Nifty 50) every session, not just a hand-picked watchlist, and screens for the biggest belief shifts, unusual activity for the current regime, and evidence-versus-trend conflicts.",
    phase: "Real-time data",
  },
  {
    title: "Calibration, shown honestly",
    icon: "calibrate",
    body:
      "Coverage and CRPS are tracked against baselines and published even when they're mediocre - a core design rule is that poor calibration is displayed as prominently as good calibration, not hidden.",
    phase: "Uncertainty core",
  },
  {
    title: "Chat grounded in stored evidence",
    icon: "chat",
    body:
      "Ask about any symbol and get answers with inline citation markers back to the exact evidence that produced them - guardrails reject unverified quotes and recommendation language rather than letting a model free-associate.",
    phase: "Agents & chat",
  },
  {
    title: "Deep analysis on demand",
    icon: "deep",
    body:
      "A multi-stage workflow (Conductor, Analyst, Skeptic review, Narrator) runs on Temporal and streams its progress live, producing a snapshot-dated report rather than a one-shot answer.",
    phase: "Alerts & deep analysis",
  },
  {
    title: "Rule-based alerts",
    icon: "alert",
    body:
      "Define threshold rules on belief changes and get notified once per crossing, with cooldowns so the same event doesn't re-fire - every rule is visible and editable, not a black box.",
    phase: "Alerts & deep analysis",
  },
  {
    title: "Analysis, never orders",
    icon: "shield",
    body:
      "StockSense explains what its agents found and how sure they are. It gives no buy or sell calls and places no orders: the decision, and the brokerage account, stay yours.",
    phase: "Scope",
  },
];

const SECTIONS = ["top", "preview", "features", "how"] as const;

const TICKERS = [
  "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "BHARTIARTL", "ITC", "SBIN", "LT", "KOTAKBANK",
  "HINDUNILVR", "AXISBANK", "MARUTI", "SUNPHARMA", "TITAN", "BAJFINANCE", "NTPC", "ONGC", "ASIANPAINT", "WIPRO",
];

const STATS: Array<{ value: number; label: string; note: string }> = [
  { value: 50, label: "stocks screened", note: "the whole Nifty 50, every session" },
  { value: 4, label: "forecast horizons", note: "nowcast, 1 day, 5 days, 20 days" },
  { value: 3, label: "scenarios per forecast", note: "re-rate, range, de-rate" },
  { value: 0, label: "orders ever placed", note: "analysis only, by design" },
];

const PRINCIPLES: Array<{ icon: keyof typeof ICONS; title: string; body: string }> = [
  { icon: "eye", title: "It shows its work", body: "Every belief links to the evidence and model run behind it. If it cannot be traced, it is not shown." },
  { icon: "link", title: "It publishes its misses", body: "Calibration and track record are on display even when they are mediocre. Poor numbers are never hidden." },
  { icon: "ban", title: "It never tells you to trade", body: "No buy or sell calls, no orders, no brokerage access. The decision stays with you." },
];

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

  // Already on the landing page, a link to "/" does nothing; bring the reader back to the top.
  const toTop = (event: MouseEvent) => {
    if (window.scrollY > 0) {
      event.preventDefault();
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  };

  return (
    <div className="landing">
      <header className="landing-nav">
        <Link to="/" className="brand" aria-label="StockSense home" onClick={toTop}>
          <Logo />
          <span>StockSense</span>
        </Link>
        <nav className="nav-pill" aria-label="Sections">
          {link("top", "Home")}
          {link("preview", "Forecast")}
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
              ANALYSIS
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
            Single-user system today. It analyses stocks and places no orders. Not investment
            advice.
          </p>
        </div>
      </section>

      <div className="ticker" aria-hidden="true">
        <div className="ticker-track">
          {[...TICKERS, ...TICKERS].map((t, i) => (
            <span key={i} className="numeric">
              {t}
            </span>
          ))}
        </div>
      </div>

      <section className="lp-stats" aria-label="At a glance">
        {STATS.map((stat, i) => (
          <Reveal key={stat.label} delay={i * 80} className="lp-stat">
            <p className="lp-stat-value gradient-text">
              <CountUp to={stat.value} />
            </p>
            <p className="lp-stat-label">{stat.label}</p>
            <p className="lp-stat-note">{stat.note}</p>
          </Reveal>
        ))}
      </section>

      <section id="preview" className="section preview-section">
        <Reveal className="preview-copy">
          <p className="eyebrow">The shape of an answer</p>
          <h2>A range you can plan around, not a number you have to trust</h2>
          <p className="section-lede">
            Where most tools hand you one confident price, StockSense draws the fan: how wide the
            plausible outcomes are at each horizon, and how likely each of three scenarios is.
            Narrow fan, strong evidence. Wide fan, honest doubt.
          </p>
          <ul className="ticks">
            <li>An 80% range at every horizon, from nowcast to 20 days</li>
            <li>A three-way scenario split that always adds up</li>
            <li>The evidence and model run behind every figure</li>
          </ul>
        </Reveal>
        <Reveal delay={120}>
          <ForecastPreview />
        </Reveal>
      </section>

      <section id="features" className="section">
        <Reveal>
          <p className="eyebrow">What it actually does</p>
          <h2>A multi-agent analysis system, built on calibrated uncertainty</h2>
        </Reveal>
        <div className="feature-grid">
          {CAPABILITIES.map((item, i) => (
            <Reveal key={item.title} as="article" delay={(i % 4) * 70} className={`card feature ${i === 0 || i === 3 ? "feature--wide" : ""}`}>
              <span className="feature-icon">{ICONS[item.icon]}</span>
              <p className="eyebrow">{item.phase}</p>
              <h3>{item.title}</h3>
              <p>{item.body}</p>
            </Reveal>
          ))}
        </div>
      </section>

      <section id="how" className="section">
        <Reveal>
          <p className="eyebrow">The method</p>
          <h2>How a forecast gets made</h2>
        </Reveal>
        <ol className="steps">
          {STEPS.map((step, i) => (
            <Reveal key={step} as="li" delay={i * 60}>
              {step}
            </Reveal>
          ))}
        </ol>
      </section>

      <section className="section principles">
        <Reveal>
          <p className="eyebrow">Our promises</p>
          <h2>Built to be doubted, so it can be trusted</h2>
        </Reveal>
        <div className="principle-grid">
          {PRINCIPLES.map((p, i) => (
            <Reveal key={p.title} delay={i * 90} className="principle">
              <span className="feature-icon">{ICONS[p.icon]}</span>
              <p className="principle-title">{p.title}</p>
              <p>{p.body}</p>
            </Reveal>
          ))}
        </div>
      </section>

      <section className="final-cta">
        <Reveal className="final-inner">
          <h2>
            Stop guessing. <span className="gradient-text">Start seeing the range.</span>
          </h2>
          <p className="section-lede">Open the dashboard and watch fifty stocks fall into place.</p>
          <div className="cta-row cta-row--center">
            <Link to="/login" className="btn-cta">
              Open the dashboard
              <Arrow />
            </Link>
            <a href="#top" className="btn-ghost" onClick={toTop}>
              Back to the top
            </a>
          </div>
        </Reveal>
      </section>

      <footer className="landing-footer">
        <Link to="/" className="brand" aria-label="StockSense home" onClick={toTop}>
          <Logo size={18} />
          <span>StockSense</span>
        </Link>
        <p>StockSense is a research and decision-support system. It places no orders. Nothing here is investment advice.</p>
      </footer>
    </div>
  );
}
