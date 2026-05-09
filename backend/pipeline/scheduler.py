from __future__ import annotations

from apscheduler.schedulers.background import BackgroundScheduler

from pipeline.runner import run_pipeline

_scheduler: BackgroundScheduler | None = None


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        return

    scheduler = BackgroundScheduler(timezone="Asia/Kolkata")
    scheduler.add_job(run_pipeline, "cron", hour=20, minute=30, id="nightly_pipeline", replace_existing=True)
    scheduler.start()
    _scheduler = scheduler
