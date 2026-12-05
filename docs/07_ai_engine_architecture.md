# BuildGuard AI — AI Engine & Sales Integrity Architecture

## 1. Objectives & Indian Real Estate Context

The BuildGuard AI engine converts raw business call audio into structured CRM intelligence and sales-integrity verification while strictly supporting **human judgment before any disciplinary or fraud conclusion**.

Indian property sales conversations present distinct technical challenges:
1. **Multilingual & Code-Mixed Speech**: Conversations frequently switch mid-sentence across **English**, **Hindi** (including Hinglish), and **Marathi** (e.g., *"Sir, 2BHK cha base rate 50 lakh aahe, pan floor rise ani parking gheun final deal 56 lakh paryant jaail"*).
2. **Indian Numbering & Terminology**: Quotes appear as *"fifty lakh"*, *"saath peti"*, *"0.6 Cr"*, *"50L"*, *"5,500 per sq ft"*, or split between *"agreement value"* and *"cash/extra component"*.
3. **Speaker Attribution**: Distinguishing whether a higher price was **quoted by the salesperson** or **asked hypothetically by the customer** (e.g., customer asking *"Is it 60 lakh?"* vs salesperson stating *"The price is 60 lakh"*).

---

## 2. End-to-End AI Processing Pipeline

```mermaid
flowchart TD
    Start["Recording Archived in S3"] --> Prep["1. Audio Normalization & VAD (16kHz Mono/Stereo Check)"]
    Prep --> DualCheck{"Stereo Dual-Channel Available?"}
    DualCheck -->|"Yes (Leg A & Leg B Separate)"| ASR_Dual["2a. Run Multilingual ASR per Channel (hi / mr / en)"]
    DualCheck -->|"No (Mono Mixed)"| ASR_Mono["2b. Run Multilingual ASR + Speaker Diarization"]
    ASR_Dual --> RoleMap["3. Map Speakers to SALESPERSON vs CUSTOMER"]
    ASR_Mono --> RoleMap
    RoleMap --> SaveTrans["4. Persist call_transcripts & Timestamped transcript_segments"]
    SaveTrans --> Extract["5. Schema-Constrained LLM Extraction (Summary, Requirements, Quoted Prices)"]
    Extract --> Norm["6. Deterministic Indian Currency & Unit Normalization (INR)"]
    Norm --> Compare["7. Deterministic Price Integrity Comparison vs Approved Flat Price"]
    Compare -->|"Within Approved Policy / No Quote"| SaveInsights["Save call_insights (No Alert)"]
    Compare -->|"Deviation or Cash Signal Detected"| CreateAlert["8. Create price_mismatch_alerts (Status: PENDING_REVIEW)"]
    CreateAlert --> Notify["9. Real-Time WebSocket + Push Notification to COMPANY_ADMIN"]
    Notify --> HumanReview["10. Mandatory Admin Human Review with Audio Replay"]
```

---

## 3. Pipeline Stages in Detail

### Stage 1 & 2: Audio Pre-processing, ASR & Speaker Separation
- **Audio Normalization**: Standardize telephony audio (`8kHz` or `16kHz`) via `ffmpeg`, trim dead silence segments with Voice Activity Detection (VAD), and validate non-empty speech duration before incurring inference cost.
- **Speaker Separation**:
  - **Preferred**: Dual-channel stereo recording (Leg A = Salesperson channel, Leg B = Customer channel), giving near-100% speaker separation accuracy even with crosstalk.
  - **Fallback**: Acoustic speaker diarization (`pyannote` or provider-native diarization) + turn-role classification using conversational openers (salesperson greeting on behalf of builder).
- **Multilingual ASR**: Evaluate models/APIs optimized for Indian accents and code-switched Hindi + Marathi + English (`Whisper large-v3` variants / `IndicWhisper` / Indian commercial ASR APIs like Sarvam, Deepgram, or Google Cloud Speech-to-Text v2 — benchmarked before production commitment). Outputs word/segment timestamps, language tags (`hi`, `mr`, `en`), and confidence scores.

### Stage 3: Structured Extraction (Schema-Constrained)
An LLM extraction step processes the speaker-attributed transcript together with call context (`project_name`, `linked_flat_id` if selected before the call, unit catalog for the company) to produce strict JSON:
- **Conversation Summary**: 3–5 concise English/bilingual bullet points + recommended next follow-up action.
- **Customer Requirements**:
  - `budget_min_inr`, `budget_max_inr`
  - `preferred_configurations` (`1BHK`, `2BHK`, `3BHK`, `Shop`)
  - `preferred_floor_or_facing`, `possession_timeline`, `loan_required`
- **Quoted Price Mentions** (array of attributed price claims):
  - `speaker_role` (`SALESPERSON` or `CUSTOMER`)
  - `raw_utterance` + `segment_id` + `start_ms`
  - `extracted_amount_raw` (e.g., `"60 lakh"`)
  - `price_context` (`BASE_PRICE`, `ALL_INCLUSIVE_ESTIMATE`, `DISCOUNT_OFFERED`, `BOOKING_TOKEN`, `OTHER_CHARGES`, `AMBIGUOUS`)
  - `target_unit_hint` (e.g., `"Tower A, 704"`, `"2BHK"`, or `null`)
  - `off_book_or_cash_signal` (boolean + verbatim quote if salesperson mentions unbilled cash/extra commission)

### Stage 4: Deterministic Price Normalization & Comparison Engine
**Crucial Design Rule**: Monetary comparison against approved builder inventory is performed **deterministically in Python/SQL**, never left to LLM arithmetic:
1. **Normalization**: Parses Indian number expressions (`lakh`/`lac` = `100,000`, `crore`/`cr` = `10,000,000`, `k` = `1,000`) into canonical `NUMERIC(14, 2)` INR.
2. **Flat Resolution**:
   - Priority 1: Use `call_sessions.flat_id` if salesperson selected a unit when initiating the call.
   - Priority 2: Match `target_unit_hint` against `flats` in `company_id` (if unambiguous).
   - If flat cannot be unambiguously matched, compare against the `min`/`max` approved range for the mentioned `unit_type` in that project and tag the alert as `UNIT_MATCH_APPROXIMATE`.
3. **Price Comparison Logic** (Example: Approved price = ₹50,00,000 vs Salesperson quoted = ₹60,00,000):
   - Ignore price mentions spoken solely by the `CUSTOMER` (unless confirmed affirmatively by the `SALESPERSON`).
   - Compare `quoted_price` against `approved_base_price` and `approved_all_inclusive_estimate` according to `price_context`.
   - Compute `variance_amount = quoted_price - approved_price` (`+₹10,00,000`) and `variance_percent` (`+20.0%`).
   - Apply company-configured tolerances (e.g., ignore small rounding or known statutory GST/stamp-duty differences when `price_context == ALL_INCLUSIVE_ESTIMATE` and within `approved_all_inclusive_estimate`).
   - Classify severity:
     - `HIGH`: Variance `> +5%` above approved ceiling, or any detected `off_book_or_cash_signal`.
     - `MEDIUM`: Variance between `+1%` and `+5%` or unauthorized underquoting below floor price.
     - `LOW` / `INFO`: Ambiguous quote context requiring quick confirmation.

---

## 4. Human-in-the-Loop Alert Lifecycle

BuildGuard AI explicitly enforces that **AI outputs are advisory indicators (`Potential Price Mismatch`), never automated fraud verdicts**.

```mermaid
stateDiagram-v2
    [*] --> PENDING_REVIEW : "Deterministic Comparator Flags Potential Mismatch"
    PENDING_REVIEW --> UNDER_REVIEW : "Admin Opens Alert & Plays Audio Segment"
    UNDER_REVIEW --> DISMISSED_FALSE_POSITIVE : "Admin Confirms Legitimate Quote (e.g., GST/Parking Included or ASR Error)"
    UNDER_REVIEW --> CLARIFICATION_REQUESTED : "Admin Requests Explanation from Salesperson"
    CLARIFICATION_REQUESTED --> DISMISSED_FALSE_POSITIVE : "Valid Explanation Verified"
    CLARIFICATION_REQUESTED --> CONFIRMED_POLICY_DEVIATION : "Unauthorized Quote Verified by Admin"
    UNDER_REVIEW --> CONFIRMED_POLICY_DEVIATION : "Clear Evidence Confirmed by Admin"
    CONFIRMED_POLICY_DEVIATION --> ESCALATED : "Formal Internal Action Logged"
```

### What the Admin Sees During Review
- **Side-by-Side Comparison Card**: Approved Base Price (`₹50,00,000`) + Approved All-Inclusive Estimate vs Extracted Salesperson Quote (`₹60,00,000`, `+20%`), clearly labeled `"Potential Price Mismatch — Pending Human Review"`.
- **Direct Audio Jump**: One-click audio playback starting 5 seconds before `start_ms` so the admin hears the exact tone and context.
- **Translated & Original Script**: Original Hindi/Marathi/English utterance plus optional English translation so non-Marathi/Hindi reviewers can inspect accurately.
- **Mandatory Reason Code on Closure**: Admin selects a disposition (`ASR_MISHEARD`, `TAXES_OR_EXTRAS_INCLUDED`, `WRONG_UNIT_MATCHED`, `UNAUTHORIZED_OVERQUOTE`, `OFF_BOOK_COMMISSION_MENTION`) and logs review notes into `alert_reviews` + `audit_logs`.

---

## 5. Graceful Failure & Cost Guardrails
- **Low-Confidence ASR**: If transcript average confidence falls below threshold (e.g., heavy background traffic noise on site), mark `call_insights.extraction_confidence = LOW` and suppress auto-escalation into high-severity alerts, flagging instead as `"Transcript Quality Low — Manual Listen Recommended"`.
- **Idempotency**: AI jobs use `call_session_id` idempotency keys so webhook retries never create duplicate alerts.
- **Data Minimization**: Audio files and transcripts sent to external ASR/LLM APIs (if cloud inference is used) must operate under zero-data-retention (ZDR) enterprise agreements, or run on self-hosted models within an Indian cloud VPC (e.g., Mumbai `ap-south-1`).
