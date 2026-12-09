"""step1_authorized_device_sim_calling

Revision ID: 3658f4627db5
Revises: bc4bb2d7691d
Create Date: 2026-12-09 16:55:56.718584
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3658f4627db5'
down_revision: Union[str, Sequence[str], None] = 'bc4bb2d7691d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Expand calling CheckConstraints to support AUTHORIZED_DEVICE_SIM mode cleanly."""
    op.drop_constraint(
        "telephony_provider_configs_provider_valid",
        "telephony_provider_configs",
        type_="check",
    )
    op.create_check_constraint(
        "telephony_provider_configs_provider_valid",
        "telephony_provider_configs",
        "provider_name IN ('MOCK', 'EXOTEL', 'AUTHORIZED_DEVICE_SIM')",
    )

    op.drop_constraint(
        "telephony_provider_configs_notice_mode_valid",
        "telephony_provider_configs",
        type_="check",
    )
    op.create_check_constraint(
        "telephony_provider_configs_notice_mode_valid",
        "telephony_provider_configs",
        "recording_notice_mode IN ('IN_APP_ONLY', 'EXOTEL_WAIT_URL', 'EXOTEL_FLOW_GREETING', 'DEVICE_IN_CALL_DISCLOSURE')",
    )

    op.drop_constraint(
        "business_calls_provider_valid",
        "business_calls",
        type_="check",
    )
    op.create_check_constraint(
        "business_calls_provider_valid",
        "business_calls",
        "provider_name IN ('MOCK', 'EXOTEL', 'AUTHORIZED_DEVICE_SIM')",
    )

    op.drop_constraint(
        "call_status_events_source_valid",
        "call_status_events",
        type_="check",
    )
    op.create_check_constraint(
        "call_status_events_source_valid",
        "call_status_events",
        "event_source IN ('INITIATE_RESPONSE', 'WEBHOOK', 'PROVIDER_SYNC', 'MOCK_SIMULATION', 'DEVICE_CLIENT_REPORT')",
    )

    op.drop_constraint(
        "call_recordings_transcription_status_valid",
        "call_recordings",
        type_="check",
    )
    op.create_check_constraint(
        "call_recordings_transcription_status_valid",
        "call_recordings",
        "transcription_status IN ('PENDING_PHASE_6', 'NOT_APPLICABLE', 'QUEUED', 'PROCESSING', 'COMPLETED', 'FAILED')",
    )

    op.drop_constraint(
        "call_recordings_ai_status_valid",
        "call_recordings",
        type_="check",
    )
    op.create_check_constraint(
        "call_recordings_ai_status_valid",
        "call_recordings",
        "ai_analysis_status IN ('PENDING_PHASE_6', 'NOT_APPLICABLE', 'QUEUED', 'PROCESSING', 'COMPLETED', 'FAILED')",
    )


def downgrade() -> None:
    """Revert calling CheckConstraints if no AUTHORIZED_DEVICE_SIM rows remain."""
    op.drop_constraint(
        "call_recordings_ai_status_valid",
        "call_recordings",
        type_="check",
    )
    op.create_check_constraint(
        "call_recordings_ai_status_valid",
        "call_recordings",
        "ai_analysis_status IN ('PENDING_PHASE_6', 'NOT_APPLICABLE')",
    )

    op.drop_constraint(
        "call_recordings_transcription_status_valid",
        "call_recordings",
        type_="check",
    )
    op.create_check_constraint(
        "call_recordings_transcription_status_valid",
        "call_recordings",
        "transcription_status IN ('PENDING_PHASE_6', 'NOT_APPLICABLE')",
    )

    op.drop_constraint(
        "call_status_events_source_valid",
        "call_status_events",
        type_="check",
    )
    op.create_check_constraint(
        "call_status_events_source_valid",
        "call_status_events",
        "event_source IN ('INITIATE_RESPONSE', 'WEBHOOK', 'PROVIDER_SYNC', 'MOCK_SIMULATION')",
    )

    op.drop_constraint(
        "business_calls_provider_valid",
        "business_calls",
        type_="check",
    )
    op.create_check_constraint(
        "business_calls_provider_valid",
        "business_calls",
        "provider_name IN ('MOCK', 'EXOTEL')",
    )

    op.drop_constraint(
        "telephony_provider_configs_notice_mode_valid",
        "telephony_provider_configs",
        type_="check",
    )
    op.create_check_constraint(
        "telephony_provider_configs_notice_mode_valid",
        "telephony_provider_configs",
        "recording_notice_mode IN ('IN_APP_ONLY', 'EXOTEL_WAIT_URL', 'EXOTEL_FLOW_GREETING')",
    )

    op.drop_constraint(
        "telephony_provider_configs_provider_valid",
        "telephony_provider_configs",
        type_="check",
    )
    op.create_check_constraint(
        "telephony_provider_configs_provider_valid",
        "telephony_provider_configs",
        "provider_name IN ('MOCK', 'EXOTEL')",
    )
