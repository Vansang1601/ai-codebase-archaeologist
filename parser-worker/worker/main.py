from __future__ import annotations
import logging
import os
import time
from sqlalchemy import func, select, text, update
from .config import get_settings
from .database import Base, engine, SessionLocal
from .models import AnalysisJob, Repository
from .pipeline import run_job

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("archaeologist-worker")
settings = get_settings()


def claim_job(db):
    if db.get_bind().dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))
    max_concurrent = max(1, int(os.getenv("ANALYSIS_MAX_CONCURRENT", "1") or "1"))
    running_count = db.scalar(
        select(func.count()).select_from(AnalysisJob).where(AnalysisJob.status == "running")
    ) or 0
    if running_count >= max_concurrent:
        return None
    # `FOR UPDATE SKIP LOCKED` makes this safe to extend to multiple PostgreSQL workers.
    stmt = (
        select(AnalysisJob)
        .where(AnalysisJob.status == "queued")
        .order_by(AnalysisJob.created_at.asc())
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    job = db.scalar(stmt)
    if job:
        job.status = "running"
        job.phase = "claimed"
        job.progress = 1
        repo = db.get(Repository, job.repository_id)
        if repo:
            repo.status = "running"
        db.commit()
    return job


def main():
    Base.metadata.create_all(bind=engine)
    if engine.dialect.name == "sqlite":
        from pathlib import Path
        from threading import Event, Thread
        signal=Event()
        def heartbeat():
            if not engine.url.database or engine.url.database==":memory:":
                return
            path=Path(engine.url.database+".heartbeat")
            while not signal.is_set():
                path.touch()
                signal.wait(10)
        Thread(target=heartbeat,daemon=True).start()
        try:
            with engine.connect() as leader:
                work_loop(leader)
        finally:
            signal.set()
        return
    # PostgreSQL releases this session lock if the worker exits or loses its connection.
    with engine.connect() as leader:
        while not leader.scalar(text("SELECT pg_try_advisory_lock(13022543)")):
            leader.rollback()
            time.sleep(settings.poll_seconds)
        leader.commit()
        with SessionLocal.begin() as db:
            db.execute(update(AnalysisJob).where(AnalysisJob.status == "running")
                       .values(status="queued", phase="recovered", progress=0))
        work_loop(leader)


def work_loop(leader):
    log.info("worker started")
    idle = 0
    while True:
        leader.execute(text("SELECT 1"))
        leader.rollback()
        db = SessionLocal()
        try:
            job = claim_job(db)
            if not job:
                db.close()
                idle = min(idle + 1, 4)
                time.sleep(min(settings.poll_seconds, 0.15 * (2 ** idle)))
                continue
            idle = 0
            log.info("processing job=%s repo=%s", job.id, job.repository_id)
            try:
                run_job(db, job)
                log.info("completed job=%s", job.id)
            except Exception as exc:
                db.rollback()
                job = db.get(AnalysisJob, job.id)
                repo = db.get(Repository, job.repository_id) if job else None
                if job and job.status == "cancelled":
                    log.info("job cancelled id=%s", job.id)
                    continue
                if job:
                    job.status = "failed"
                    job.phase = "failed"
                    job.error = f"{type(exc).__name__}: {str(exc)[:500]}"
                if repo:
                    repo.status = "failed"
                db.commit()
                log.exception("job failed id=%s", getattr(job, "id", "unknown"))
        finally:
            db.close()


if __name__ == "__main__":
    main()
