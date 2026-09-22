from __future__ import annotations

from dataclasses import dataclass, field

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

# ENHANCEMENT_PLAN.md §6.1: the bridge from "news" to "time horizon". Every
# event type carries a default durability (days its effect plausibly
# persists) - a *prior* the LLM tier may nudge per-article (see
# agent/news_analyst.py's clamp), and what keeps catalyst scoring sane when
# no LLM key is configured at all (the heuristic tier below).

_vader = SentimentIntensityAnalyzer()


@dataclass(frozen=True)
class EventTypeSpec:
    key: str
    # Fixed direction ("positive" | "negative") for event types whose sign is
    # unambiguous from the type alone; None for types the plan marks "±" or
    # "?" (MA_ACQUISITION, MANAGEMENT_CHANGE, ...) - those fall back to VADER
    # sentiment over the article text, both here and in news_analyst.py.
    direction_default: str | None
    durability_min: int
    durability_max: int
    durability_default: int
    routes_toward: str
    # Substrings matched case-insensitively over "title + body" for the
    # zero-LLM heuristic tier (§6.2's "keyword rules per event type").
    keywords: tuple[str, ...] = field(default_factory=tuple)


_OTHER_SPEC = EventTypeSpec(
    key="OTHER",
    direction_default="neutral",
    durability_min=1,
    durability_max=14,
    durability_default=7,
    routes_toward="Short",
    keywords=(),
)

EVENT_TAXONOMY: dict[str, EventTypeSpec] = {
    spec.key: spec
    for spec in [
        EventTypeSpec(
            key="EARNINGS_BEAT",
            direction_default="positive",
            durability_min=20, durability_max=60, durability_default=35,
            routes_toward="Swing / Medium",
            keywords=(
                "beats estimates", "beat estimates", "profit jumps", "profit surges",
                "net profit rises", "record profit", "better than expected",
                "tops estimates", "strong quarterly results", "earnings beat",
                "profit rises", "profit soars",
            ),
        ),
        EventTypeSpec(
            key="EARNINGS_MISS",
            direction_default="negative",
            durability_min=20, durability_max=60, durability_default=35,
            routes_toward="Swing / Medium",
            keywords=(
                "misses estimates", "below estimates", "profit falls", "posts loss",
                "net loss", "disappointing results", "weak quarterly results",
                "earnings miss", "profit declines", "profit slips", "profit drops",
            ),
        ),
        EventTypeSpec(
            key="GUIDANCE_RAISE",
            direction_default="positive",
            durability_min=40, durability_max=120, durability_default=70,
            routes_toward="Medium",
            keywords=(
                "raises guidance", "ups guidance", "raises outlook",
                "upgrades guidance", "revises guidance upward", "raises full-year guidance",
            ),
        ),
        EventTypeSpec(
            key="GUIDANCE_CUT",
            direction_default="negative",
            durability_min=40, durability_max=120, durability_default=70,
            routes_toward="Medium",
            keywords=(
                "cuts guidance", "lowers guidance", "cuts outlook",
                "downgrades guidance", "revises guidance downward", "trims guidance",
            ),
        ),
        EventTypeSpec(
            key="MA_ACQUISITION",
            direction_default=None,  # + for target, ? for acquirer - let VADER decide
            durability_min=30, durability_max=180, durability_default=90,
            routes_toward="Swing / Medium",
            keywords=(
                "to acquire", "acquisition of", "merger with", "to merge",
                "acquires stake", "buyout", "to be acquired", "stake sale",
                "acquires majority stake", "all-cash deal",
            ),
        ),
        EventTypeSpec(
            key="ORDER_WIN",
            direction_default="positive",
            durability_min=20, durability_max=90, durability_default=45,
            routes_toward="Swing",
            keywords=(
                "wins contract", "bags order", "secures order", "wins order",
                "bags contract", "awarded contract", "secures contract",
                "order win", "wins deal", "lowest bidder",
            ),
        ),
        EventTypeSpec(
            key="CAPEX_EXPANSION",
            direction_default="positive",
            durability_min=120, durability_max=540, durability_default=250,
            routes_toward="Long",
            keywords=(
                "capex plan", "capacity expansion", "new plant", "expansion plan",
                "to invest", "greenfield project", "new manufacturing facility",
                "brownfield expansion",
            ),
        ),
        EventTypeSpec(
            key="NEW_PRODUCT_LAUNCH",
            direction_default="positive",
            durability_min=30, durability_max=180, durability_default=80,
            routes_toward="Medium / Long",
            keywords=("launches", "unveils", "new product launch", "rolls out", "introduces new"),
        ),
        EventTypeSpec(
            key="ANALYST_UPGRADE",
            direction_default="positive",
            durability_min=3, durability_max=10, durability_default=6,
            routes_toward="Short",
            keywords=(
                "upgrades rating", "upgraded to buy", "raises target price",
                "analyst upgrade", "brokerage upgrades", "initiates coverage with buy",
            ),
        ),
        EventTypeSpec(
            key="ANALYST_DOWNGRADE",
            direction_default="negative",
            durability_min=3, durability_max=10, durability_default=6,
            routes_toward="Short",
            keywords=(
                "downgrades rating", "downgraded to sell", "cuts target price",
                "analyst downgrade", "brokerage downgrades",
            ),
        ),
        EventTypeSpec(
            key="INDEX_INCLUSION",
            direction_default="positive",
            durability_min=5, durability_max=15, durability_default=8,
            routes_toward="Short",
            keywords=("added to nifty", "index inclusion", "to be included in", "joins sensex", "added to sensex"),
        ),
        EventTypeSpec(
            key="INDEX_EXCLUSION",
            direction_default="negative",
            durability_min=5, durability_max=15, durability_default=8,
            routes_toward="Short",
            keywords=("removed from nifty", "index exclusion", "excluded from", "dropped from sensex", "dropped from nifty"),
        ),
        EventTypeSpec(
            key="REGULATORY_PROBE",
            direction_default="negative",
            durability_min=90, durability_max=540, durability_default=200,
            routes_toward="Avoid",
            keywords=(
                "under probe", "sebi probe", "regulatory probe", "investigation launched",
                "raided by", "under investigation", "ed raids", "cbi probe", "income tax raid",
            ),
        ),
        EventTypeSpec(
            key="FRAUD_ALLEGATION",
            direction_default="negative",
            durability_min=90, durability_max=540, durability_default=200,
            routes_toward="Avoid",
            keywords=("fraud allegation", "accounting fraud", "fraud case", "siphoning funds", "fraud charges"),
        ),
        EventTypeSpec(
            key="LITIGATION",
            direction_default="negative",
            durability_min=60, durability_max=360, durability_default=150,
            routes_toward="Avoid / Watch",
            keywords=("lawsuit", "litigation", "court case", "legal notice", "sued by", "files case against"),
        ),
        EventTypeSpec(
            key="MANAGEMENT_CHANGE",
            direction_default=None,
            durability_min=60, durability_max=180, durability_default=100,
            routes_toward="Medium",
            keywords=(
                "ceo resigns", "cfo resigns", "steps down as", "appoints new ceo",
                "management reshuffle", "md resigns", "resigns as chairman",
            ),
        ),
        EventTypeSpec(
            key="DIVIDEND_BUYBACK",
            direction_default="positive",
            durability_min=10, durability_max=30, durability_default=18,
            routes_toward="Short / Income",
            keywords=("declares dividend", "announces buyback", "share buyback", "interim dividend", "final dividend"),
        ),
        EventTypeSpec(
            key="CREDIT_RATING_CHANGE",
            direction_default=None,
            durability_min=30, durability_max=120, durability_default=60,
            routes_toward="Medium",
            keywords=("rating upgraded", "rating downgraded", "crisil upgrades", "icra downgrades", "credit rating revised"),
        ),
        EventTypeSpec(
            key="MACRO_POLICY",
            direction_default=None,
            durability_min=20, durability_max=90, durability_default=45,
            routes_toward="Medium (sector tilt)",
            keywords=("rbi policy", "repo rate", "government policy", "budget impact", "import duty", "export duty", "gst rate"),
        ),
        EventTypeSpec(
            key="PROMOTER_PLEDGE_STAKE",
            direction_default=None,
            durability_min=30, durability_max=120, durability_default=60,
            routes_toward="Medium / Avoid",
            keywords=("promoter pledge", "pledged shares", "promoter stake sale", "promoter increases stake", "stake pledged"),
        ),
        EventTypeSpec(
            key="SOCIAL_BUZZ_RUMOUR",
            direction_default=None,
            durability_min=1, durability_max=3, durability_default=2,
            routes_toward="Speculative",
            keywords=("rumour", "rumor", "reportedly in talks", "sources say", "buzz around", "market talk"),
        ),
        _OTHER_SPEC,
    ]
}

# tier1=1.0, tier2=0.8, tier3=0.5 - §6.5's source-credibility weight.
SOURCE_TIER_WEIGHT: dict[int, float] = {1: 1.0, 2: 0.8, 3: 0.5}
_DEFAULT_SOURCE_TIER_WEIGHT = 0.5


def source_tier_weight(tier: int | None) -> float:
    return SOURCE_TIER_WEIGHT.get(tier, _DEFAULT_SOURCE_TIER_WEIGHT)


def get_spec(event_type: str | None) -> EventTypeSpec:
    if not event_type:
        return _OTHER_SPEC
    return EVENT_TAXONOMY.get(event_type.strip().upper(), _OTHER_SPEC)


def clamp_durability(event_type: str | None, durability_days: int | float | None) -> int:
    """LLM may override the prior "within a clamped range (±50%)" (§6.1)."""
    spec = get_spec(event_type)
    if durability_days is None:
        return spec.durability_default
    lo = max(spec.durability_min, spec.durability_default * 0.5)
    hi = min(spec.durability_max, spec.durability_default * 1.5)
    return int(round(max(lo, min(hi, float(durability_days)))))


def classify_heuristic(title: str, body: str | None) -> dict:
    """Fully deterministic fallback (§6.2): keyword rules per event type +
    VADER for direction when the event type itself doesn't fix a sign. Same
    "keeps the repo runnable with zero API keys" principle as
    agent/scorer.py::_heuristic_score.
    """
    text = f"{title or ''} {(body or '')[:2000]}".lower()

    best_spec = _OTHER_SPEC
    best_hits = 0
    for spec in EVENT_TAXONOMY.values():
        if spec.key == "OTHER":
            continue
        hits = sum(1 for kw in spec.keywords if kw in text)
        if hits > best_hits:
            best_hits = hits
            best_spec = spec

    compound = _vader.polarity_scores(text[:5000])["compound"]
    if best_spec.direction_default is not None:
        direction = best_spec.direction_default
    elif compound > 0.05:
        direction = "positive"
    elif compound < -0.05:
        direction = "negative"
    else:
        direction = "neutral"

    base = 0.3 if best_hits else 0.2
    magnitude = round(min(1.0, base + abs(compound) * 0.7), 2)

    return {
        "event_type": best_spec.key,
        "direction": direction,
        "magnitude": magnitude,
        "durability_days": best_spec.durability_default,
        "is_speculative": best_spec.key == "SOCIAL_BUZZ_RUMOUR",
        "is_price_moving": best_hits > 0,
        "one_line": (title or "")[:160],
        "confidence": "LOW",
    }
