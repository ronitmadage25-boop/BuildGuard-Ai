"""Global PostgreSQL heavy-AI execution slot guard to prevent simultaneous OOM on 16 GB hosts."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import and_, or_, select, text
from sqlalchemy.orm import Session

from app.modules.transcription.models import (
    ConversationAnalysisJob,
    PropertyPriceVerificationJob,
    SpeakerDiarizationJob,
    TranscriptionJob,
    utc_now,
)

HEAVY_AI_CLAIM_LOCK_KEY = 906301


def acquire_heavy_ai_claim_xact_lock(db: Session) -> bool:
    """Acquire non-blocking PostgreSQL transaction-scoped advisory lock before claiming any heavy AI job."""
    acquired = db.execute(
        text("SELECT pg_try_advisory_xact_lock(:key)"),
        {"key": HEAVY_AI_CLAIM_LOCK_KEY},
    ).scalar()
    return bool(acquired)


def is_heavy_ai_slot_busy(db: Session, *, max_age_seconds: int = 1200) -> bool:
    """Return True if any Transcription, Diarization, Analysis, or Price Verification worker holds an active fresh job."""
    cutoff = utc_now() - timedelta(seconds=max(60, max_age_seconds))

    for model_cls in (
        TranscriptionJob,
        SpeakerDiarizationJob,
        ConversationAnalysisJob,
        PropertyPriceVerificationJob,
    ):
        active = db.scalar(
            select(model_cls.id)
            .where(
                model_cls.status == "PROCESSING",
                or_(
                    and_(
                        model_cls.heartbeat_at.is_not(None),
                        model_cls.heartbeat_at >= cutoff,
                    ),
                    and_(
                        model_cls.heartbeat_at.is_(None),
                        model_cls.started_at >= cutoff,
                    ),
                ),
            )
            .limit(1)
        )
        if active is not None:
            return True
    return False
