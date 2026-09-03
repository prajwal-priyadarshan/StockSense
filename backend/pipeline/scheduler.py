from __future__ import annotations

from apscheduler.schedulers.background import BackgroundScheduler

from pipeline.discovery_ingest import ingest_discovery_signals
from pipeline.entity_link_ingest import link_pending_articles
from pipeline.news_ingest import ingest_news
from pipeline.runner import run_pipeline
from pipeline.universe_ingest import ingest_expanded_universe

_scheduler: BackgroundScheduler | None = None


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        return

    scheduler = BackgroundScheduler(timezone="Asia/Kolkata")
    scheduler.add_job(run_pipeline, "cron", hour=20, minute=30, id="nightly_pipeline", replace_existing=True)
    # Market-wide crawl (ENHANCEMENT_PLAN.md §10): every 30 min, market hours,
    # weekdays. coalesce+max_instances=1 so a slow run never stacks with the
    # next tick; both jobs are no-ops (never raise) on a dead/blocked source.
    scheduler.add_job(
        ingest_news,
        "cron",
        day_of_week="mon-fri",
        hour="8-20",
        minute="0,30",
        id="news_ingest",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    scheduler.add_job(
        ingest_discovery_signals,
        "cron",
        day_of_week="mon-fri",
        hour="8-20",
        minute="0,30",
        id="discovery_ingest",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    # Entity linking (ENHANCEMENT_PLAN.md §5): offset 5 min after news_ingest
    # so each run has fresh unlinked articles waiting for it.
    scheduler.add_job(
        link_pending_articles,
        "cron",
        day_of_week="mon-fri",
        hour="8-20",
        minute="5,35",
        id="entity_link_ingest",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    # Expanded-universe load (§5.1): the Nifty 500 list changes rarely, so
    # once a day (well before market open) is plenty.
    scheduler.add_job(
        ingest_expanded_universe,
        "cron",
        hour=6,
        minute=0,
        id="universe_ingest",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    scheduler.start()
    _scheduler = scheduler
