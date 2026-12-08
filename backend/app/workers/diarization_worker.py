"""Durable PostgreSQL-backed background worker for local Pyannote Community-1 diarization.

Run from backend directory on Windows:
    .\\.venv\\Scripts\\python.exe -m app.workers.diarization_worker
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import socket
import sys
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor

import app.db.models  # noqa: F401
from app.core.config import get_settings
from app.db.session import get_session_factory
from app.modules.transcription.diarization_service import (
    claim_next_queued_diarization_job,
    process_claimed_diarization_job,
    recover_stale_diarization_jobs,
    update_diarization_job_heartbeat,
)
from app.modules.transcription.worker_coordination import (
    acquire_heavy_ai_claim_xact_lock,
    is_heavy_ai_slot_busy,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("buildguard.diarization_worker")


def _process_with_heartbeat(job_id, stop_event: threading.Event) -> None:
    settings = get_settings()
    session_factory = get_session_factory()
    heartbeat_stop = threading.Event()

    def _beat() -> None:
        while not heartbeat_stop.wait(timeout=30.0) and not stop_event.is_set():
            try:
                with session_factory() as hdb:
                    update_diarization_job_heartbeat(hdb, job_id=job_id)
            except Exception:
                logger.exception("Failed updating diarization heartbeat for job %s", job_id)

    hb_thread = threading.Thread(target=_beat, daemon=True)
    hb_thread.start()
    try:
        with session_factory() as pdb:
            result_job = process_claimed_diarization_job(
                pdb, job_id=job_id, settings=settings
            )
            logger.info(
                "Finished diarization job=%s status=%s duration=%ss",
                result_job.id,
                result_job.status,
                result_job.processing_duration_seconds,
            )
    finally:
        heartbeat_stop.set()
        hb_thread.join(timeout=2.0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="BuildGuard AI Pyannote Community-1 Diarization Worker"
    )
    parser.add_argument("--once", action="store_true", help="Process queued jobs and exit.")
    parser.add_argument("--max-jobs", type=int, default=0, help="Stop after N jobs.")
    parser.add_argument(
        "--worker-id",
        default=f"diarizer-{socket.gethostname()}-{os.getpid()}",
        help="Worker identifier stamped on claimed jobs.",
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    if not settings.diarization_enabled:
        logger.warning("DIARIZATION_ENABLED is false; diarization worker exiting.")
        return 0

    stop_event = threading.Event()

    def _handle_signal(signum, _frame) -> None:
        logger.info("Received shutdown signal (%s); draining active jobs...", signum)
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)

    concurrency = max(1, settings.diarization_worker_concurrency)
    poll_sec = max(0.5, settings.diarization_poll_interval_seconds)

    logger.info(
        "Diarization worker started id=%s model=%s device=%s offline=%s concurrency=%d",
        args.worker_id,
        settings.diarization_model,
        settings.diarization_device,
        settings.diarization_offline_mode,
        concurrency,
    )

    session_factory = get_session_factory()
    processed_total = 0
    with ThreadPoolExecutor(max_workers=concurrency) as executor:
        active_futures: set[Future[None]] = set()
        last_recovery = 0.0

        while not stop_event.is_set():
            done = {f for f in active_futures if f.done()}
            for fut in done:
                active_futures.remove(fut)
                try:
                    fut.result()
                except Exception:
                    logger.exception("Unhandled exception in diarization worker future.")
                processed_total += 1

            now_mono = time.monotonic()
            if now_mono - last_recovery >= 60.0:
                try:
                    with session_factory() as rdb:
                        rec_cnt = recover_stale_diarization_jobs(rdb, settings=settings)
                        if rec_cnt:
                            logger.warning("Recovered %d stale diarization job(s).", rec_cnt)
                except Exception:
                    logger.exception("Error while checking stale diarization jobs.")
                last_recovery = now_mono

            if args.max_jobs > 0 and processed_total >= args.max_jobs:
                break

            claimed_any = False
            while (
                not stop_event.is_set()
                and len(active_futures) < concurrency
                and (
                    args.max_jobs <= 0
                    or processed_total + len(active_futures) < args.max_jobs
                )
            ):
                with session_factory() as cdb:
                    if not acquire_heavy_ai_claim_xact_lock(cdb) or is_heavy_ai_slot_busy(cdb):
                        job = None
                    else:
                        job = claim_next_queued_diarization_job(
                            cdb, worker_id=args.worker_id
                        )
                if job is None:
                    break
                claimed_any = True
                logger.info(
                    "Claimed queued diarization job=%s recording=%s",
                    job.id,
                    job.audio_recording_id,
                )
                fut = executor.submit(_process_with_heartbeat, job.id, stop_event)
                active_futures.add(fut)

            if args.once and not claimed_any and not active_futures:
                break

            stop_event.wait(timeout=0.25 if active_futures else poll_sec)

        for fut in list(active_futures):
            try:
                fut.result()
            except Exception:
                logger.exception("Diarization worker drain error.")

    logger.info("Diarization worker stopped cleanly (processed=%d).", processed_total)
    return 0


if __name__ == "__main__":
    sys.exit(main())
