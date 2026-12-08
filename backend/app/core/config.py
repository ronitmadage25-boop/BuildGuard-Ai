from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application settings loaded privately from backend/.env or environment."""

    app_name: str = "BuildGuard AI Backend"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    database_url: str = ""
    test_database_url: str = ""

    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 14

    login_rate_limit_attempts: int = 5
    login_rate_limit_window_seconds: int = 300
    activation_token_expire_hours: int = 24
    password_reset_token_expire_minutes: int = 30

    storage_backend: str = "local"
    local_storage_dir: str = str(BACKEND_ROOT / "storage" / "uploads")
    max_upload_size_bytes: int = 5 * 1024 * 1024
    allowed_image_mime_types: list[str] = [
        "image/jpeg",
        "image/png",
        "image/webp",
    ]
    booking_reservation_ttl_hours: int = 48

    # Phase 5 Step 1: Office network trust, Business Calling, and Exotel configuration
    telephony_provider: str = "mock"
    telephony_public_base_url: str = ""
    trusted_proxy_cidrs: list[str] = []

    exotel_account_sid: str = ""
    exotel_api_key: str = ""
    exotel_api_token: str = ""
    exotel_subdomain: str = "api.in.exotel.com"
    exotel_caller_id: str = ""
    exotel_recording_channels: str = "dual"
    exotel_wait_url: str = ""
    exotel_flow_url: str = ""
    exotel_webhook_token: str = ""
    exotel_webhook_hmac_secret: str = ""
    exotel_webhook_allowed_cidrs: list[str] = []
    exotel_request_timeout_seconds: float = 10.0
    exotel_kyc_verified: bool = False

    call_initiation_rate_limit_attempts: int = 10
    call_initiation_rate_limit_window_seconds: int = 60
    recording_max_size_bytes: int = 50 * 1024 * 1024
    recording_retention_days: int = 180
    recording_download_max_retries: int = 3

    # Phase 6.1: Local AI Audio Transcription Engine (Faster-Whisper on CPU)
    ai_transcription_enabled: bool = True
    whisper_model: str = "small"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    whisper_cpu_threads: int = 4
    whisper_language: str = "auto"
    whisper_vad_filter: bool = True
    whisper_word_timestamps: bool = True
    whisper_beam_size: int = 5
    whisper_condition_on_previous_text: bool = False
    whisper_initial_prompt: str = ""
    whisper_model_cache_dir: str = str(BACKEND_ROOT / "storage" / "whisper_models")
    transcription_worker_concurrency: int = 1
    transcription_poll_interval_seconds: float = 2.0
    transcription_stale_job_timeout_seconds: int = 900
    transcription_max_retries: int = 3
    max_audio_upload_mb: int = 100
    max_audio_duration_minutes: int = 60

    # Phase 6.2: Local AI Speaker Diarization (Pyannote Community-1 on CPU)
    hf_token: str = ""
    diarization_enabled: bool = True
    diarization_model: str = "pyannote/speaker-diarization-community-1"
    diarization_device: str = "cpu"
    diarization_model_cache_dir: str = str(BACKEND_ROOT / "storage" / "diarization_models")
    diarization_offline_mode: bool = False
    diarization_worker_concurrency: int = 1
    diarization_poll_interval_seconds: float = 2.0
    diarization_stale_job_timeout_seconds: int = 1200
    diarization_max_retries: int = 3
    diarization_auto_speaker_count: bool = True
    diarization_default_min_speakers: int | None = None
    diarization_default_max_speakers: int | None = None
    diarization_torch_threads: int = 4

    # Phase 6.3: Local AI Conversation Analysis (Ollama + Qwen3 4B)
    ai_analysis_enabled: bool = True
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3:4b"
    ollama_temperature: float = 0.0
    ollama_context_length: int = 4096
    ollama_timeout_seconds: int = 300
    ollama_keep_alive: str = "60s"
    ollama_disable_thinking: bool = True
    analysis_worker_concurrency: int = 1
    analysis_poll_interval_seconds: float = 2.0
    analysis_stale_job_timeout_seconds: int = 1200
    analysis_max_retries: int = 3
    analysis_chunk_max_chars: int = 2400
    analysis_chunk_overlap_segments: int = 3
    analysis_rule_version: str = "rules-v1.0"
    analysis_prompt_version: str = "prompt-v1.0"

    # Phase 6.4: Database-Grounded Property Price Verification
    price_verification_enabled: bool = True
    price_variance_review_threshold_percent: float = 0.5

    # Phase 6.5: Unified Automated AI Pipeline, Ingestion & Intelligence Center
    ai_pipeline_enabled: bool = True
    ai_pipeline_max_concurrent_runs: int = 1
    ai_default_auto_pipeline_on_manual_upload: bool = False
    ai_default_auto_pipeline_on_authorized_ingestion: bool = True

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
