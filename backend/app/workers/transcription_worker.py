"""Durable PostgreSQL-backed background worker for local Faster-Whisper transcription.

Run from backend directory on Windows:
    .\\.venv\\Scripts\\python.exe -m app.workers.transcription_worker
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
from app.modules.transcription.service import (
    claim_next_queued_job,
    process_claimed_job,
    recover_stale_jobs,
    update_job_heartbeat,
)
from app.modules.transcription.worker_coordination import (
    acquire_heavy_ai_claim_xact_lock,
    is_heavy_ai_slot_busy,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("buildguard.transcription_worker")


def _process_with_heartbeat(job_id, stop_event: threading.Event) -> None:
    settings = get_settings()
    session_factory = get_session_factory()
    heartbeat_stop = threading.Event()

    def _beat() -> None:
        while not heartbeat_stop.wait(timeout=30.0) and not stop_event.is_set():
            try:
                with session_factory() as hdb:
                    update_job_heartbeat(hdb, job_id=job_id)
            except Exception:
                logger.exception("Failed updating heartbeat for job %s", job_id)

    hb_thread = threading.Thread(target=_beat, daemon=True)
    hb_thread.start()
    try:
        with session_factory() as pdb:
            result_job = process_claimed_job(pdb, job_id=job_id, settings=settings)
            logger.info(
                "Finished job=%s status=%s duration=%ss",
                result_job.id,
                result_job.status,
                result_job.processing_duration_seconds,
            )
    finally:
        heartbeat_stop.set()
        hb_thread.join(timeout=2.0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="BuildGuard AI Faster-Whisper Transcription Worker")
    parser.add_argument("--once", action="store_true", help="Process available queued jobs and exit.")
    parser.add_argument("--max-jobs", type=int, default=0, help="Optional maximum jobs before exiting.")
    parser.add_argument(
        "--worker-id",
        default=f"{socket.gethostname()}-{os.getpid()}",
        help="Identifier recorded on claimed jobs.",
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    if not settings.ai_transcription_enabled:
        logger.warning("AI_TRANSCRIPTION_ENABLED is false; worker exiting cleanly.")
        return 0

    stop_event = threading.Event()

    def _handle_signal(signum, _frame) -> None:
        logger.info("Received shutdown signal (%s); draining active jobs...", signum)
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)

    concurrency = max(1, settings.transcription_worker_concurrency)
    poll_sec = max(0.5, settings.transcription_poll_interval_seconds)

    logger.info(
        "Transcription worker started id=%s model=%s device=%s compute=%s concurrency=%d",
        args.worker_id,
        settings.whisper_model,
        settings.whisper_device,
        settings.whisper_compute_type,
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
                    logger.exception("Unhandled exception inside transcription worker future.")
                processed_total += 1

            now_mono = time.monotonic()
            if now_mono - last_recovery >= 60.0:
                try:
                    with session_factory() as rdb:
                        rec_count = recover_stale_jobs(rdb, settings=settings)
                        if rec_count:
                            logger.warning("Recovered %d stale transcription job(s).", rec_count)
                except Exception:
                    logger.exception("Error while checking stale transcription jobs.")
                last_recovery = now_mono

            if args.max_jobs > 0 and processed_total >= args.max_jobs:
                break

            claimed_any = False
            while (
                not stop_event.is_set()
                and len(active_futures) < concurrency
                and (args.max_jobs <= 0 or processed_total + len(active_futures) < args.max_jobs)
            ):
                with session_factory() as cdb:
                    if not acquire_heavy_ai_claim_xact_lock(cdb) or is_heavy_ai_slot_busy(cdb):
                        job = None
                    else:
                        job = claim_next_queued_job(cdb, worker_id=args.worker_id)
                if job is None:
                    break
                claimed_any = True
                logger.info("Claimed queued transcription job=%s recording=%s", job.id, job.audio_recording_id)
                fut = executor.submit(_process_with_heartbeat, job.id, stop_event)
                active_futures.add(fut)

            if args.once and not claimed_any and not active_futures:
                break

            stop_event.wait(timeout=0.25 if active_futures else poll_sec)

        # Drain remaining futures gracefully
        for fut in list(active_futures):
            try:
                fut.result()
            except Exception:
                logger.exception("Worker drain error.")

    logger.info("Transcription worker stopped cleanly (processed=%d).", processed_total)
    return 0


if __name__ == "__main__":
    sys.exit(main())
