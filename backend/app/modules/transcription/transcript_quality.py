"""Phase 6.3 Transcript Quality Protection & Ambiguous Monetary/ASR Validation."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field


@dataclass(frozen=True)
class AnalysisInputSegment:
    """Normalized read-only segment supplied to transcript quality checks & Qwen3 analysis."""

    segment_index: int
    source_segment_id: uuid.UUID | None
    speaker_attributed_segment_id: uuid.UUID | None
    start_seconds: float
    end_seconds: float
    speaker_label: str
    verified_speaker_role: str | None
    speaker_display_name: str | None
    attribution_status: str  # "ASSIGNED" | "UNCERTAIN" | "UNDIARIZED"
    text: str
    original_text: str
    has_admin_correction: bool = False
    avg_logprob: float | None = None
    no_speech_prob: float | None = None
    compression_ratio: float | None = None
    overlap_detected: bool = False


@dataclass(frozen=True)
class TranscriptQualityWarning:
    code: str
    severity: str  # "WARNING" | "CRITICAL"
    segment_index: int | None
    message: str
    excerpt: str | None = None


@dataclass(frozen=True)
class TranscriptQualityReport:
    is_sufficient_for_analysis: bool
    needs_human_review: bool
    recommended_status: str  # "COMPLETED" | "NEEDS_REVIEW" | "INSUFFICIENT_EVIDENCE"
    warnings: list[TranscriptQualityWarning] = field(default_factory=list)
    questionable_segment_indices: set[int] = field(default_factory=set)
    ambiguous_monetary_notes: list[str] = field(default_factory=list)
    uncertain_speaker_ratio: float = 0.0


# Matches currency symbol with tiny/truncated 1-2 digit value lacking scale unit (e.g. "₹68")
_SUSPECT_SHORT_RUPEE_RE = re.compile(
    r"(?:₹|Rs\.?)\s*(\d{1,2})(?!\s*(?:lakh|lac|lakhs|cr|crore|crores|k|thousand|hundred|%|percent|per\b|\d))",
    re.IGNORECASE,
)
# Repeated n-gram hallucination pattern (e.g. same word/phrase repeated 3+ consecutive times)
_WORD_RE = re.compile(r"[\w\u0900-\u097F]+")
# Corrupted replacement char, excessive garbage punctuation, control chars
_CORRUPT_CHAR_RE = re.compile(r"(\ufffd|[\x00-\x08\x0b\x0c\x0e-\x1f]{1,}|[?!*#@~]{4,})")


def _has_repetitive_loop(text: str) -> bool:
    tokens = [t.lower() for t in _WORD_RE.findall(text)]
    if len(tokens) < 6:
        return False
    # Check single-token or bigram loop repeated 3+ consecutive times
    for n in (1, 2, 3):
        if len(tokens) < n * 3:
            continue
        for i in range(0, len(tokens) - n * 3 + 1):
            gram = tokens[i : i + n]
            if (
                tokens[i + n : i + 2 * n] == gram
                and tokens[i + 2 * n : i + 3 * n] == gram
            ):
                return True
    return False


def validate_transcript_quality(
    segments: list[AnalysisInputSegment],
) -> TranscriptQualityReport:
    """Assess transcript reliability prior to contextual risk analysis."""
    if not segments:
        return TranscriptQualityReport(
            is_sufficient_for_analysis=False,
            needs_human_review=True,
            recommended_status="INSUFFICIENT_EVIDENCE",
            warnings=[
                TranscriptQualityWarning(
                    code="EMPTY_TRANSCRIPT",
                    severity="CRITICAL",
                    segment_index=None,
                    message="No transcribed segments are available for conversation analysis.",
                )
            ],
        )

    total_chars = sum(len(s.text.strip()) for s in segments)
    if total_chars < 15:
        return TranscriptQualityReport(
            is_sufficient_for_analysis=False,
            needs_human_review=True,
            recommended_status="INSUFFICIENT_EVIDENCE",
            warnings=[
                TranscriptQualityWarning(
                    code="INSUFFICIENT_TEXT_LENGTH",
                    severity="CRITICAL",
                    segment_index=None,
                    message="Transcribed speech is too short to support reliable contextual analysis.",
                )
            ],
        )

    warnings: list[TranscriptQualityWarning] = []
    questionable_indices: set[int] = set()
    ambiguous_monetary: list[str] = []

    consecutive_identical = 0
    prev_norm = ""
    corrupt_count = 0
    repetitive_count = 0
    uncertain_spk_count = 0
    low_asr_quality_count = 0

    for seg in segments:
        text = seg.text.strip()
        norm = " ".join(_WORD_RE.findall(text.lower()))

        if _CORRUPT_CHAR_RE.search(text):
            corrupt_count += 1
            questionable_indices.add(seg.segment_index)
            warnings.append(
                TranscriptQualityWarning(
                    code="CORRUPTED_CHARACTERS",
                    severity="CRITICAL",
                    segment_index=seg.segment_index,
                    message="Corrupted or unreadable character sequence detected; verify segment against audio.",
                    excerpt=text[:140],
                )
            )

        if _has_repetitive_loop(text):
            repetitive_count += 1
            questionable_indices.add(seg.segment_index)
            warnings.append(
                TranscriptQualityWarning(
                    code="REPETITIVE_ASR_LOOP",
                    severity="WARNING",
                    segment_index=seg.segment_index,
                    message="Segment contains repeated phrase loop typical of ASR decoding artifacts.",
                    excerpt=text[:140],
                )
            )

        if norm and norm == prev_norm:
            consecutive_identical += 1
            if consecutive_identical >= 2:
                repetitive_count += 1
                questionable_indices.add(seg.segment_index)
                warnings.append(
                    TranscriptQualityWarning(
                        code="DUPLICATE_CONSECUTIVE_SEGMENT",
                        severity="WARNING",
                        segment_index=seg.segment_index,
                        message="Consecutive identical transcript segments detected; verify against audio.",
                        excerpt=text[:140],
                    )
                )
        else:
            consecutive_identical = 0
        prev_norm = norm

        # Detect suspiciously truncated currency expressions like "₹68" missing lakh/crore
        for match in _SUSPECT_SHORT_RUPEE_RE.finditer(text):
            note = f"Segment #{seg.segment_index + 1}: Ambiguous monetary figure '{match.group(0)}' without unit (e.g., lakh/crore)."
            ambiguous_monetary.append(note)
            questionable_indices.add(seg.segment_index)
            warnings.append(
                TranscriptQualityWarning(
                    code="AMBIGUOUS_MONETARY_UNIT",
                    severity="WARNING",
                    segment_index=seg.segment_index,
                    message=note,
                    excerpt=text[:140],
                )
            )

        if seg.avg_logprob is not None and seg.avg_logprob < -1.05:
            low_asr_quality_count += 1
            questionable_indices.add(seg.segment_index)
            warnings.append(
                TranscriptQualityWarning(
                    code="LOW_ASR_DECODING_CONFIDENCE",
                    severity="WARNING",
                    segment_index=seg.segment_index,
                    message="Automated speech recognition reported low acoustic log-probability on this segment; replay audio to confirm exact wording.",
                    excerpt=text[:140],
                )
            )

        if seg.compression_ratio is not None and seg.compression_ratio > 2.4:
            repetitive_count += 1
            questionable_indices.add(seg.segment_index)
            warnings.append(
                TranscriptQualityWarning(
                    code="HIGH_COMPRESSION_ARTIFACT",
                    severity="WARNING",
                    segment_index=seg.segment_index,
                    message="High ASR compression ratio suggests possible text repetition or garbled output.",
                    excerpt=text[:140],
                )
            )

        if seg.attribution_status == "UNCERTAIN":
            uncertain_spk_count += 1

    n = len(segments)
    uncertain_ratio = round(uncertain_spk_count / float(n), 3)
    if uncertain_ratio >= 0.4:
        warnings.append(
            TranscriptQualityWarning(
                code="AMBIGUOUS_SPEAKER_ATTRIBUTION",
                severity="WARNING",
                segment_index=None,
                message=(
                    f"{uncertain_spk_count} of {n} segments have uncertain speaker attribution. "
                    "Verify speaker roles before confirming findings."
                ),
            )
        )

    bad_ratio = len(questionable_indices) / float(n)
    severe_corrupt_ratio = (corrupt_count + repetitive_count) / float(n)

    if severe_corrupt_ratio > 0.6 and (n - corrupt_count - repetitive_count) < 2:
        return TranscriptQualityReport(
            is_sufficient_for_analysis=False,
            needs_human_review=True,
            recommended_status="INSUFFICIENT_EVIDENCE",
            warnings=warnings,
            questionable_segment_indices=questionable_indices,
            ambiguous_monetary_notes=ambiguous_monetary,
            uncertain_speaker_ratio=uncertain_ratio,
        )

    needs_review = bool(warnings) or bad_ratio >= 0.25 or low_asr_quality_count > 0
    return TranscriptQualityReport(
        is_sufficient_for_analysis=True,
        needs_human_review=needs_review,
        recommended_status="NEEDS_REVIEW" if needs_review else "COMPLETED",
        warnings=warnings,
        questionable_segment_indices=questionable_indices,
        ambiguous_monetary_notes=ambiguous_monetary,
        uncertain_speaker_ratio=uncertain_ratio,
    )
