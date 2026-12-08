"""Pure interval analytics and word/segment alignment for Phase 6.2 speaker diarization."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class RawDiarizationInterval:
    speaker_label: str
    timeline_kind: str  # "REGULAR" | "EXCLUSIVE"
    start_seconds: float
    end_seconds: float


@dataclass(frozen=True)
class OverlapWindow:
    start_seconds: float
    end_seconds: float
    speakers: tuple[str, ...]

    @property
    def duration_seconds(self) -> float:
        return max(0.0, self.end_seconds - self.start_seconds)


@dataclass(frozen=True)
class EnrichedDiarizationInterval:
    speaker_label: str
    timeline_kind: str
    sequence_index: int
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    is_overlapping: bool
    overlapping_speakers: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SpeakerStatsSummary:
    speaker_label: str
    total_speaking_seconds: float
    exclusive_speaking_seconds: float
    turn_count: int
    speaking_percentage: float
    is_additional_speaker: bool


@dataclass(frozen=True)
class SourceTranscriptSegmentInput:
    source_segment_id: uuid.UUID | None
    sequence_index: int
    start_seconds: float
    end_seconds: float
    text: str
    words_json: list[dict[str, Any]] | None = None


@dataclass(frozen=True)
class AlignedSegmentData:
    sequence_index: int
    source_transcription_segment_id: uuid.UUID | None
    speaker_label: str  # "SPEAKER_00" or "UNCERTAIN"
    attribution_status: str  # "ASSIGNED" | "UNCERTAIN"
    attribution_confidence: float | None
    overlap_detected: bool
    split_from_word_timestamps: bool
    start_seconds: float
    end_seconds: float
    text: str


def compute_overlapping_windows(
    regular_intervals: list[RawDiarizationInterval],
) -> list[OverlapWindow]:
    """Identify contiguous intervals where 2+ distinct speakers speak simultaneously."""
    cleaned = [
        iv
        for iv in regular_intervals
        if iv.timeline_kind == "REGULAR" and iv.end_seconds > iv.start_seconds
    ]
    if len(cleaned) < 2:
        return []

    events: list[tuple[float, int, str]] = []
    for iv in cleaned:
        events.append((round(iv.start_seconds, 4), 1, iv.speaker_label))
        events.append((round(iv.end_seconds, 4), -1, iv.speaker_label))
    events.sort(key=lambda e: (e[0], e[1]))

    active_counts: dict[str, int] = {}
    windows: list[OverlapWindow] = []
    prev_t: float | None = None

    idx = 0
    n = len(events)
    while idx < n:
        t = events[idx][0]
        if prev_t is not None and t > prev_t + 1e-4:
            active_speakers = tuple(sorted(k for k, v in active_counts.items() if v > 0))
            if len(active_speakers) >= 2:
                if (
                    windows
                    and abs(windows[-1].end_seconds - prev_t) <= 1e-3
                    and windows[-1].speakers == active_speakers
                ):
                    prev = windows[-1]
                    windows[-1] = OverlapWindow(
                        start_seconds=prev.start_seconds,
                        end_seconds=t,
                        speakers=active_speakers,
                    )
                else:
                    windows.append(
                        OverlapWindow(
                            start_seconds=prev_t,
                            end_seconds=t,
                            speakers=active_speakers,
                        )
                    )
        while idx < n and events[idx][0] == t:
            _, delta, spk = events[idx]
            active_counts[spk] = max(0, active_counts.get(spk, 0) + delta)
            idx += 1
        prev_t = t

    return windows


def enrich_intervals_with_overlaps(
    intervals: list[RawDiarizationInterval],
    overlap_windows: list[OverlapWindow],
) -> list[EnrichedDiarizationInterval]:
    """Attach overlap flags and partner speaker lists to REGULAR and EXCLUSIVE turns."""
    by_kind: dict[str, list[RawDiarizationInterval]] = {"REGULAR": [], "EXCLUSIVE": []}
    for iv in intervals:
        if iv.end_seconds <= iv.start_seconds:
            continue
        by_kind.setdefault(iv.timeline_kind, []).append(iv)

    enriched: list[EnrichedDiarizationInterval] = []
    for kind, items in by_kind.items():
        items.sort(key=lambda x: (x.start_seconds, x.end_seconds, x.speaker_label))
        for seq_idx, iv in enumerate(items):
            overlaps: set[str] = set()
            for w in overlap_windows:
                overlap_amt = min(iv.end_seconds, w.end_seconds) - max(
                    iv.start_seconds, w.start_seconds
                )
                if overlap_amt > 0.02:
                    for s in w.speakers:
                        if s != iv.speaker_label:
                            overlaps.add(s)
            enriched.append(
                EnrichedDiarizationInterval(
                    speaker_label=iv.speaker_label,
                    timeline_kind=kind,
                    sequence_index=seq_idx,
                    start_seconds=round(iv.start_seconds, 3),
                    end_seconds=round(iv.end_seconds, 3),
                    duration_seconds=round(max(0.0, iv.end_seconds - iv.start_seconds), 3),
                    is_overlapping=bool(overlaps),
                    overlapping_speakers=sorted(overlaps),
                )
            )
    return enriched


def compute_speaker_statistics(
    *,
    regular_intervals: list[RawDiarizationInterval],
    exclusive_intervals: list[RawDiarizationInterval],
    expected_speaker_count: int | None = None,
) -> tuple[list[SpeakerStatsSummary], bool]:
    """Summarize speaking time, turn counts, percentages, and extra-speaker indicator.

    Uses REGULAR intervals for speaking duration so overlapping turns are faithfully
    credited to each speaker, and computes speaking share over total summed speaker time.
    """
    reg = [iv for iv in regular_intervals if iv.timeline_kind == "REGULAR" and iv.end_seconds > iv.start_seconds]
    exc = [iv for iv in exclusive_intervals if iv.timeline_kind == "EXCLUSIVE" and iv.end_seconds > iv.start_seconds]

    speakers_seen: set[str] = {iv.speaker_label for iv in reg} | {iv.speaker_label for iv in exc}
    if not speakers_seen:
        return [], False

    first_seen: dict[str, float] = {}
    reg_secs: dict[str, float] = {s: 0.0 for s in speakers_seen}
    reg_turns: dict[str, int] = {s: 0 for s in speakers_seen}
    exc_secs: dict[str, float] = {s: 0.0 for s in speakers_seen}

    for iv in reg:
        reg_secs[iv.speaker_label] += iv.end_seconds - iv.start_seconds
        reg_turns[iv.speaker_label] += 1
        first_seen[iv.speaker_label] = min(
            first_seen.get(iv.speaker_label, iv.start_seconds), iv.start_seconds
        )
    for iv in exc:
        exc_secs[iv.speaker_label] += iv.end_seconds - iv.start_seconds
        if reg_turns[iv.speaker_label] == 0:
            first_seen[iv.speaker_label] = min(
                first_seen.get(iv.speaker_label, iv.start_seconds), iv.start_seconds
            )

    basis_secs = {
        s: (reg_secs[s] if reg_secs[s] > 0 else exc_secs[s]) for s in speakers_seen
    }
    total_basis = sum(basis_secs.values())

    possible_additional = (
        expected_speaker_count is not None and len(speakers_seen) > expected_speaker_count
    )
    extra_speakers: set[str] = set()
    if possible_additional and expected_speaker_count is not None:
        # Mark tail speakers sorted by shortest total duration conservatively as additional
        ranked_desc = sorted(
            speakers_seen,
            key=lambda s: (-basis_secs[s], first_seen.get(s, 0.0), s),
        )
        extra_speakers = set(ranked_desc[expected_speaker_count:])

    ordered = sorted(speakers_seen, key=lambda s: (first_seen.get(s, 0.0), s))
    summaries = [
        SpeakerStatsSummary(
            speaker_label=s,
            total_speaking_seconds=round(basis_secs[s], 2),
            exclusive_speaking_seconds=round(exc_secs[s], 2),
            turn_count=reg_turns[s],
            speaking_percentage=round((basis_secs[s] / total_basis) * 100.0, 1)
            if total_basis > 0
            else 0.0,
            is_additional_speaker=(s in extra_speakers),
        )
        for s in ordered
    ]
    return summaries, possible_additional


def _overlap_duration(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    return max(0.0, min(a_end, b_end) - max(a_start, b_start))


def _match_interval_speaker(
    *,
    start: float,
    end: float,
    exclusive_intervals: list[RawDiarizationInterval],
) -> tuple[str, str, float]:
    """Match a short time window against exclusive speaker turns with uncertainty threshold."""
    span = max(0.01, end - start)
    scores: dict[str, float] = {}
    for iv in exclusive_intervals:
        ov = _overlap_duration(start, end, iv.start_seconds, iv.end_seconds)
        if ov > 0:
            scores[iv.speaker_label] = scores.get(iv.speaker_label, 0.0) + ov

    if not scores:
        # Small tolerance lookup around boundary silence/breath (<= 0.15s)
        nearest_speaker: str | None = None
        nearest_dist = 0.151
        mid = 0.5 * (start + end)
        for iv in exclusive_intervals:
            dist = 0.0
            if mid < iv.start_seconds:
                dist = iv.start_seconds - end
            elif mid > iv.end_seconds:
                dist = start - iv.end_seconds
            if dist <= 0.15 and dist < nearest_dist:
                nearest_dist = dist
                nearest_speaker = iv.speaker_label
        if nearest_speaker:
            return nearest_speaker, "ASSIGNED", 0.65
        return "UNCERTAIN", "UNCERTAIN", 0.0

    ranked = sorted(scores.items(), key=lambda x: (-x[1], x[0]))
    top_spk, top_ov = ranked[0]
    total_covered = sum(scores.values())
    runner_ov = ranked[1][1] if len(ranked) > 1 else 0.0
    share_of_covered = top_ov / max(1e-6, total_covered)
    coverage_of_span = total_covered / span

    if coverage_of_span >= 0.2 and share_of_covered >= 0.60 and (
        (top_ov - runner_ov) / max(1e-6, total_covered) >= 0.12 or len(ranked) == 1
    ):
        return top_spk, "ASSIGNED", round(min(1.0, share_of_covered), 3)

    return "UNCERTAIN", "UNCERTAIN", round(share_of_covered, 3)


def _join_word_tokens(words: list[dict[str, Any]]) -> str:
    joined = "".join(str(w.get("word", "")) for w in words).strip()
    if not joined:
        joined = " ".join(str(w.get("word", "")).strip() for w in words if w.get("word")).strip()
    return joined


def align_transcript_to_speakers(
    *,
    transcription_segments: list[SourceTranscriptSegmentInput],
    regular_intervals: list[RawDiarizationInterval],
    exclusive_intervals: list[RawDiarizationInterval],
    overlap_windows: list[OverlapWindow] | None = None,
) -> list[AlignedSegmentData]:
    """Reconcile Faster-Whisper segments and word timings with exclusive speaker turns.

    Preserves all original words verbatim without altering text. Splits a segment at exact
    word boundaries only when timing evidence clearly transitions between speakers.
    """
    exc = sorted(
        [
            iv
            for iv in exclusive_intervals
            if iv.timeline_kind == "EXCLUSIVE" and iv.end_seconds > iv.start_seconds
        ],
        key=lambda x: (x.start_seconds, x.end_seconds),
    )
    ov_windows = (
        overlap_windows
        if overlap_windows is not None
        else compute_overlapping_windows(regular_intervals)
    )

    def _has_overlap(s: float, e: float) -> bool:
        return any(_overlap_duration(s, e, w.start_seconds, w.end_seconds) > 0.05 for w in ov_windows)

    aligned: list[AlignedSegmentData] = []
    for seg in sorted(transcription_segments, key=lambda x: x.sequence_index):
        words = [
            w
            for w in (seg.words_json or [])
            if isinstance(w, dict)
            and w.get("start") is not None
            and w.get("end") is not None
            and str(w.get("word", "")).strip()
        ]

        # Word-level boundary alignment when words_json is available
        if words:
            word_assigns: list[tuple[dict[str, Any], str, str, float]] = []
            for w in words:
                ws = float(w["start"])
                we = max(ws, float(w["end"]))
                spk, st, conf = _match_interval_speaker(
                    start=ws, end=we, exclusive_intervals=exc
                )
                word_assigns.append((w, spk, st, conf))

            # Conservative smoothing: absorb single stray word sandwich inside same speaker
            if len(word_assigns) >= 3:
                smoothed = list(word_assigns)
                for i in range(1, len(word_assigns) - 1):
                    prev_spk = smoothed[i - 1][1]
                    curr_spk = smoothed[i][1]
                    next_spk = smoothed[i + 1][1]
                    if (
                        curr_spk != prev_spk
                        and prev_spk == next_spk
                        and prev_spk != "UNCERTAIN"
                    ):
                        dur = float(smoothed[i][0]["end"]) - float(smoothed[i][0]["start"])
                        if dur < 0.35:
                            w, _, _, _ = smoothed[i]
                            smoothed[i] = (w, prev_spk, "ASSIGNED", 0.75)
                word_assigns = smoothed

            groups: list[list[tuple[dict[str, Any], str, str, float]]] = []
            for item in word_assigns:
                if groups and groups[-1][0][1] == item[1] and groups[-1][0][2] == item[2]:
                    groups[-1].append(item)
                else:
                    groups.append([item])

            did_split = len(groups) > 1
            for grp_idx, grp in enumerate(groups):
                g_words = [x[0] for x in grp]
                g_text = _join_word_tokens(g_words)
                if not g_text:
                    continue
                g_start = (
                    seg.start_seconds
                    if grp_idx == 0 and not did_split
                    else max(seg.start_seconds, round(float(g_words[0]["start"]), 3))
                )
                g_end = (
                    seg.end_seconds
                    if grp_idx == len(groups) - 1 and not did_split
                    else min(max(g_start, seg.end_seconds), round(float(g_words[-1]["end"]), 3))
                )
                if did_split and grp_idx == len(groups) - 1:
                    g_end = max(g_start, round(seg.end_seconds, 3))
                avg_conf = round(sum(x[3] for x in grp) / len(grp), 3)
                aligned.append(
                    AlignedSegmentData(
                        sequence_index=len(aligned),
                        source_transcription_segment_id=seg.source_segment_id,
                        speaker_label=grp[0][1],
                        attribution_status=grp[0][2],
                        attribution_confidence=avg_conf,
                        overlap_detected=_has_overlap(g_start, g_end),
                        split_from_word_timestamps=did_split,
                        start_seconds=round(g_start, 3),
                        end_seconds=round(max(g_start, g_end), 3),
                        text=g_text,
                    )
                )
            continue

        # Fallback: segment-level attribution without word timestamps
        spk, st, conf = _match_interval_speaker(
            start=seg.start_seconds, end=seg.end_seconds, exclusive_intervals=exc
        )
        aligned.append(
            AlignedSegmentData(
                sequence_index=len(aligned),
                source_transcription_segment_id=seg.source_segment_id,
                speaker_label=spk,
                attribution_status=st,
                attribution_confidence=conf,
                overlap_detected=_has_overlap(seg.start_seconds, seg.end_seconds),
                split_from_word_timestamps=False,
                start_seconds=round(seg.start_seconds, 3),
                end_seconds=round(max(seg.start_seconds, seg.end_seconds), 3),
                text=seg.text,
            )
        )

    return aligned
