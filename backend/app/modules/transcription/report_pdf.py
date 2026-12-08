"""Deterministic open-source exporters (TXT, JSON, CSV, printable HTML, minimal PDF 1.4) for Unified AI Reports."""

from __future__ import annotations

import csv
import html
import io
import json
import textwrap
from typing import Any


def _ascii_pdf_safe(text: str) -> str:
    """Transliterate non-Latin-1 text cleanly so Helvetica PDF Type1 encoding never drops chars silently."""
    out: list[str] = []
    for ch in text:
        code = ord(ch)
        if 32 <= code <= 126:
            if ch in ("\\", "(", ")"):
                out.append("\\" + ch)
            else:
                out.append(ch)
        elif ch == "₹":
            out.append("INR ")
        elif code in (0x2013, 0x2014):
            out.append("-")
        elif ch == "\n":
            out.append(" ")
        else:
            out.append("?")
    return "".join(out)


def render_report_txt(payload: dict[str, Any]) -> str:
    meta = payload.get("recording_metadata", {})
    proc = payload.get("processing_and_models", {})
    speakers = payload.get("detected_speakers", [])
    concerns = payload.get("potential_policy_concerns", [])
    monetary = payload.get("monetary_statements", [])
    matches = payload.get("verified_property_matches", [])
    comparisons = payload.get("price_comparisons", [])
    decisions = payload.get("administrator_decisions", [])
    warnings = payload.get("transcript_quality_warnings", [])
    limitations = payload.get("analysis_limitations", [])

    lines: list[str] = [
        "=" * 72,
        "BUILDGUARD AI — UNIFIED CONVERSATION INTELLIGENCE REPORT",
        "=" * 72,
        f"Recording Title : {meta.get('title', 'Untitled')}",
        f"Recording ID    : {meta.get('recording_id', '')}",
        f"Source Type     : {meta.get('source_type', '')}",
        f"Recorded At     : {meta.get('recorded_at') or 'Unspecified'}",
        f"Duration        : {meta.get('duration_seconds', 0)}s",
        f"Customer        : {meta.get('customer_name') or 'Unlinked'}",
        f"Salesperson     : {meta.get('employee_name') or 'Unlinked'}",
        "",
        "PROCESSING & MODEL VERSIONS",
        "-" * 72,
        f"Overall Status  : {proc.get('overall_status', 'UNKNOWN')}",
        f"Report Version  : v{proc.get('report_version', 1)} (stale={proc.get('is_stale', False)})",
        f"Whisper Model   : {proc.get('transcription_model') or 'N/A'} (lang={proc.get('detected_language') or 'N/A'})",
        f"Diarization     : {proc.get('diarization_model') or 'N/A'} (speakers={proc.get('speaker_count', 'N/A')})",
        f"Analysis Engine : {proc.get('analysis_model') or 'N/A'} ({proc.get('rule_version') or ''})",
        "",
        "CONVERSATION SUMMARY",
        "-" * 72,
        payload.get("conversation_summary") or "No automated conversation summary recorded.",
        "",
        "DISCUSSED CUSTOMER REQUIREMENTS",
        "-" * 72,
    ]
    reqs = payload.get("discussed_customer_requirements") or []
    if reqs:
        lines.extend(f"- {r}" for r in reqs)
    else:
        lines.append("- None extracted.")

    lines.extend(["", "DETECTED SPEAKERS", "-" * 72])
    if speakers:
        for sp in speakers:
            lines.append(
                f"- {sp.get('speaker_label')} | role={sp.get('verified_speaker_role') or 'UNCONFIRMED'} "
                f"| status={sp.get('attribution_status')} | display={sp.get('display_name') or '—'} "
                f"| speaking={sp.get('total_speaking_seconds', 0)}s"
            )
    else:
        lines.append("- Single / unseparated speaker stream.")

    lines.extend(["", "POTENTIAL POLICY CONCERNS (REQUIRES HUMAN VERIFICATION)", "-" * 72])
    if concerns:
        for c in concerns:
            lines.append(
                f"[{c.get('review_priority')}] {c.get('category')} ({c.get('start_seconds')}s - {c.get('end_seconds')}s) | review={c.get('review_status')}"
            )
            lines.append(f"  Evidence : \"{c.get('exact_quote') or ''}\"")
            lines.append(f"  Reason   : {c.get('reason') or ''}")
    else:
        lines.append("- No potential policy concerns flagged.")

    lines.extend(["", "EXTRACTED MONETARY STATEMENTS & PROPERTY VERIFICATION", "-" * 72])
    for m in monetary:
        lines.append(
            f"- '{m.get('raw_amount_text')}' -> INR {m.get('effective_amount_inr') or 'UNCLEAR'} "
            f"[{m.get('effective_classification')}] @{m.get('start_seconds')}s"
        )
    if not monetary:
        lines.append("- No monetary statements extracted.")

    for pm in matches:
        lines.append(
            f"- Match: {pm.get('match_status')} ({pm.get('match_method')}) -> {pm.get('matched_unit_label') or 'Unresolved'}"
        )
    for cmp in comparisons:
        lines.append(
            f"- Comparison Outcome: {cmp.get('outcome')} | Quoted={cmp.get('quoted_amount')} "
            f"| Expected={cmp.get('expected_deal_value')} | Diff={cmp.get('unexplained_difference')} ({cmp.get('variance_percentage')}%)"
        )
        lines.append(f"  Detail: {cmp.get('explanation')}")

    lines.extend(["", "ADMINISTRATOR DECISIONS & AUDIT REVIEWS", "-" * 72])
    if decisions:
        for d in decisions:
            lines.append(
                f"- {d.get('source_kind')} [{d.get('review_status')}] at {d.get('reviewed_at') or '—'}: {d.get('notes') or 'No notes'}"
            )
    else:
        lines.append("- No review decisions finalized yet.")

    lines.extend(["", "TRANSCRIPT QUALITY WARNINGS & LIMITATIONS", "-" * 72])
    for w in warnings:
        lines.append(f"- Warning: {w.get('message') if isinstance(w, dict) else w}")
    for lim in limitations:
        lines.append(f"- Limitation: {lim}")

    lines.append("")
    lines.append("NOTICE: Automated findings assist compliance review only and do not establish misconduct without human verification.")
    return "\n".join(lines)


def render_report_csv(payload: dict[str, Any]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    meta = payload.get("recording_metadata", {})
    writer.writerow(
        [
            "section",
            "recording_id",
            "recording_title",
            "category_or_outcome",
            "priority",
            "review_status",
            "start_seconds",
            "end_seconds",
            "speaker",
            "quoted_amount_inr",
            "expected_amount_inr",
            "difference_inr",
            "evidence_or_detail",
        ]
    )
    for c in payload.get("potential_policy_concerns", []):
        writer.writerow(
            [
                "POLICY_CONCERN",
                meta.get("recording_id", ""),
                meta.get("title", ""),
                c.get("category", ""),
                c.get("review_priority", ""),
                c.get("review_status", ""),
                c.get("start_seconds", ""),
                c.get("end_seconds", ""),
                c.get("verified_speaker_role") or c.get("speaker_label") or "",
                "",
                "",
                "",
                c.get("exact_quote") or c.get("reason") or "",
            ]
        )
    for cmp in payload.get("price_comparisons", []):
        writer.writerow(
            [
                "PRICE_VERIFICATION",
                meta.get("recording_id", ""),
                meta.get("title", ""),
                cmp.get("outcome", ""),
                cmp.get("review_priority", ""),
                cmp.get("review_status", ""),
                cmp.get("start_seconds", ""),
                cmp.get("end_seconds", ""),
                cmp.get("speaker_label") or "",
                cmp.get("quoted_amount") or "",
                cmp.get("expected_deal_value") or "",
                cmp.get("unexplained_difference") or "",
                cmp.get("explanation") or "",
            ]
        )
    for m in payload.get("monetary_statements", []):
        writer.writerow(
            [
                "MONETARY_STATEMENT",
                meta.get("recording_id", ""),
                meta.get("title", ""),
                m.get("effective_classification", ""),
                "",
                "",
                m.get("start_seconds", ""),
                m.get("end_seconds", ""),
                m.get("verified_speaker_role") or m.get("speaker_label") or "",
                m.get("effective_amount_inr") or "",
                "",
                "",
                m.get("exact_quote") or "",
            ]
        )
    return buf.getvalue()


def render_report_html(payload: dict[str, Any]) -> str:
    meta = payload.get("recording_metadata", {})
    proc = payload.get("processing_and_models", {})
    esc = lambda v: html.escape(str(v or "—"))

    concerns_rows = "".join(
        f"<tr><td>{esc(c.get('category'))}</td><td>{esc(c.get('review_priority'))}</td>"
        f"<td>{esc(c.get('start_seconds'))}s - {esc(c.get('end_seconds'))}s</td>"
        f"<td>{esc(c.get('exact_quote'))}</td><td>{esc(c.get('review_status'))}</td></tr>"
        for c in payload.get("potential_policy_concerns", [])
    ) or "<tr><td colspan='5'>No potential policy concerns flagged.</td></tr>"

    price_rows = "".join(
        f"<tr><td>{esc(p.get('outcome'))}</td><td>{esc(p.get('property_display_label'))}</td>"
        f"<td>{esc(p.get('quoted_amount'))}</td><td>{esc(p.get('expected_deal_value'))}</td>"
        f"<td>{esc(p.get('unexplained_difference'))}</td><td>{esc(p.get('review_status'))}</td></tr>"
        for p in payload.get("price_comparisons", [])
    ) or "<tr><td colspan='6'>No price comparisons computed.</td></tr>"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>BuildGuard AI Report - {esc(meta.get('title'))}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #0F172A; margin: 32px; background: #FFFFFF; }}
  h1 {{ color: #0B1F3A; font-size: 20px; border-bottom: 2px solid #2563EB; padding-bottom: 8px; }}
  h2 {{ color: #0F172A; font-size: 14px; margin-top: 22px; text-transform: uppercase; letter-spacing: .04em; }}
  .grid {{ display: grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap: 8px 18px; background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 8px; padding: 14px; font-size: 13px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 12px; }}
  th, td {{ border: 1px solid #E2E8F0; padding: 8px; text-align: left; vertical-align: top; }}
  th {{ background: #F1F5F9; font-weight: 600; }}
  .disclaimer {{ margin-top: 24px; padding: 12px; background: #FFFBEB; border: 1px solid #FDE68A; border-radius: 6px; font-size: 12px; color: #92400E; }}
  @media print {{ body {{ margin: 16px; }} }}
</style>
</head>
<body>
  <h1>BuildGuard AI — Unified Conversation Intelligence Report</h1>
  <div class="grid">
    <div><strong>Title:</strong> {esc(meta.get('title'))}</div>
    <div><strong>Status:</strong> {esc(proc.get('overall_status'))} (v{esc(proc.get('report_version'))})</div>
    <div><strong>Customer:</strong> {esc(meta.get('customer_name'))}</div>
    <div><strong>Salesperson:</strong> {esc(meta.get('employee_name'))}</div>
    <div><strong>Duration / Source:</strong> {esc(meta.get('duration_seconds'))}s · {esc(meta.get('source_type'))}</div>
    <div><strong>Models:</strong> Whisper {esc(proc.get('transcription_model'))} · {esc(proc.get('diarization_model'))} · {esc(proc.get('analysis_model'))}</div>
  </div>
  <h2>Conversation Summary</h2>
  <p style="font-size:13px;line-height:1.5;">{esc(payload.get('conversation_summary'))}</p>
  <h2>Potential Policy Concerns</h2>
  <table><thead><tr><th>Category</th><th>Priority</th><th>Timestamp</th><th>Quoted Evidence</th><th>Review</th></tr></thead><tbody>{concerns_rows}</tbody></table>
  <h2>Database-Grounded Price Comparisons</h2>
  <table><thead><tr><th>Outcome</th><th>Property</th><th>Quoted</th><th>Expected</th><th>Difference</th><th>Review</th></tr></thead><tbody>{price_rows}</tbody></table>
  <div class="disclaimer">Automated AI outputs assist compliance review only and require administrator verification before concluding discrepancies or misconduct.</div>
</body>
</html>"""


def render_report_pdf_bytes(payload: dict[str, Any]) -> bytes:
    """Generate a valid minimal multi-page PDF 1.4 binary document using built-in Helvetica without external deps."""
    txt = render_report_txt(payload)
    wrapped_lines: list[str] = []
    for raw_line in txt.splitlines():
        safe = _ascii_pdf_safe(raw_line)
        if not safe.strip():
            wrapped_lines.append("")
        else:
            wrapped_lines.extend(textwrap.wrap(safe, width=92) or [""])

    lines_per_page = 48
    pages_lines = [
        wrapped_lines[i : i + lines_per_page]
        for i in range(0, max(1, len(wrapped_lines)), lines_per_page)
    ]

    objects: list[bytes] = []
    # Obj 1: Catalog, Obj 2: Pages placeholder, Obj 3: Font
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    objects.append(b"")  # placeholder for Pages
    objects.append(
        b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
    )

    page_obj_nums: list[int] = []
    next_obj_num = 4
    for page_lines in pages_lines:
        stream_cmds = ["BT", "/F1 9.5 Tf", "45 755 Td", "13 TL"]
        first = True
        for ln in page_lines:
            if first:
                stream_cmds.append(f"({ln}) Tj")
                first = False
            else:
                stream_cmds.append(f"T* ({ln}) Tj")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1", errors="replace")

        content_num = next_obj_num
        page_num = next_obj_num + 1
        next_obj_num += 2
        page_obj_nums.append(page_num)

        objects.append(
            f"{content_num} 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        )
        objects.append(
            f"{page_num} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_num} 0 R >>\nendobj\n".encode("ascii")
        )

    kids_str = " ".join(f"{n} 0 R" for n in page_obj_nums)
    objects[1] = f"2 0 obj\n<< /Type /Pages /Count {len(page_obj_nums)} /Kids [{kids_str}] >>\nendobj\n".encode("ascii")

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)


def render_report_json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, indent=2, ensure_ascii=False, default=str).encode("utf-8")
