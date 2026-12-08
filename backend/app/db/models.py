"""Central SQLAlchemy model registry for Alembic metadata discovery."""

from app.db.base import Base
from app.modules.audit.models import AuditLog
from app.modules.bookings.models import Booking
from app.modules.calling.models import (
    AuthorizedOfficeNetwork,
    BusinessCall,
    CallRecording,
    CallStatusEvent,
    TelephonyProviderConfig,
)
from app.modules.construction.models import (
    ConstructionMedia,
    ConstructionMilestone,
    ConstructionUpdate,
    ProjectAssignment,
)
from app.modules.crm.models import Customer, Lead, LeadActivity
from app.modules.identity.models import (
    AccountActivationToken,
    Company,
    EmployeeProfile,
    PasswordResetToken,
    RefreshToken,
    Role,
    User,
)
from app.modules.inventory.models import (
    Project,
    ProjectFloor,
    ProjectWing,
    PropertyPriceHistory,
    PropertyUnit,
)
from app.modules.transcription.models import (
    AudioRecording,
    ConversationAnalysisFinding,
    ConversationAnalysisJob,
    ConversationAnalysisResult,
    DetectedSpeaker,
    SpeakerAttributedSegment,
    SpeakerDiarizationJob,
    SpeakerDiarizationResult,
    SpeakerInterval,
    TranscriptCorrection,
    TranscriptionJob,
    TranscriptionResult,
    TranscriptionSegment,
)

__all__ = [
    "Base",
    "Company",
    "Role",
    "User",
    "EmployeeProfile",
    "RefreshToken",
    "AccountActivationToken",
    "PasswordResetToken",
    "AuditLog",
    "Project",
    "ProjectWing",
    "ProjectFloor",
    "PropertyUnit",
    "PropertyPriceHistory",
    "Customer",
    "Lead",
    "LeadActivity",
    "ProjectAssignment",
    "ConstructionMilestone",
    "ConstructionUpdate",
    "ConstructionMedia",
    "Booking",
    "AuthorizedOfficeNetwork",
    "TelephonyProviderConfig",
    "BusinessCall",
    "CallStatusEvent",
    "CallRecording",
    "AudioRecording",
    "TranscriptionJob",
    "TranscriptionResult",
    "TranscriptionSegment",
    "SpeakerDiarizationJob",
    "SpeakerDiarizationResult",
    "DetectedSpeaker",
    "SpeakerInterval",
    "SpeakerAttributedSegment",
    "TranscriptCorrection",
    "ConversationAnalysisJob",
    "ConversationAnalysisResult",
    "ConversationAnalysisFinding",
]
