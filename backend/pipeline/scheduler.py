from __future__ import annotations

from apscheduler.schedulers.background import BackgroundScheduler

from pipeline.discovery_ingest import ingest_discovery_signals
from pipeline.news_ingest import ingest_news
from pipeline.runner import run_pipeline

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
    scheduler.start()
    _scheduler = scheduler
