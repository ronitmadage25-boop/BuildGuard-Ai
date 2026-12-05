# BuildGuard AI — Indian Cloud Telephony Feasibility & Risk Assessment

> **IMPORTANT ARCHITECTURAL DISCLAIMER**: All vendor capabilities, regulatory interpretations, Flutter SDK support, webhook payloads, audio streaming features, and pricing estimates documented below are **unverified feasibility items** requiring formal vendor evaluation, legal/compliance verification, and a technical sandbox Proof-of-Concept (Phase 5A) before Phase 5 implementation commits to a provider.

---

## 1. Telephony Requirements Summary

BuildGuard AI's business calling workflow requires:
- Initiating outbound calls from an authorized office network via backend API.
- Terminating calls to ordinary Indian mobile/landline PSTN numbers (`+91`) without requiring any customer app or internet.
- Presenting a consistent, recognizable business Caller ID (CLI/DID) to improve buyer answer rates.
- Playing an automated call-recording disclosure prompt upon connection.
- Producing high-clarity call recordings (ideally dual-channel stereo) retrievable securely to our S3 storage.
- Emitting real-time signed lifecycle & recording webhooks.

---

## 2. Candidate Indian Cloud Telephony Providers (To Be Evaluated)

| Provider Category | Candidate Examples to Evaluate | Key Verification Questions |
| :--- | :--- | :--- |
| **Indian Enterprise CPaaS / Cloud Telephony** | Exotel, Knowlarity (Gupshup), Ozonetel, MyOperator, TeleCMI | Do they support programmatic API-triggered Click-to-Call + stereo recordings + signed webhooks + self-serve sandbox? |
| **Global CPaaS with India PSTN Presence** | Plivo (India), Twilio (India / Elastic SIP) | What are current DoT/TRAI restrictions for Indian local DIDs, domestic PSTN termination, and KYC onboarding times? |
| **SIP Trunk + Self-Hosted Media Server** | Licensed Indian TSP SIP Trunk (Tata/Airtel/Jio) + Asterisk/FreeSWITCH | Operational overhead vs flexibility (full stereo control and WebRTC, but requires strict DoT OSP / premise compliance). |

---

## 3. Architecture Feasibility: Calling Modes

```mermaid
flowchart LR
    subgraph Opt1["Option 1: Server-Initiated PSTN Bridge (Click-to-Call)"]
        F1["Flutter App (Office Network)"] -->|"HTTPS API"| B1["FastAPI Backend"]
        B1 -->|"REST Trigger"| P1["Cloud Telephony Provider"]
        P1 -->|"PSTN Leg A"| S1["Salesperson Registered Phone"]
        P1 -->|"PSTN Leg B"| C1["Customer SIM Phone"]
    end

    subgraph Opt2["Option 2: In-App VoIP (WebRTC / SIP) to PSTN"]
        F2["Flutter App + VoIP SDK (Office Network)"] -->|"HTTPS API"| B2["FastAPI Backend"]
        B2 -->|"Session Token"| F2
        F2 -->|"VoIP Audio over Office Wi-Fi"| P2["Cloud Telephony Media Gateway"]
        P2 -->|"PSTN Leg"| C2["Customer SIM Phone"]
    end
```

### Feasibility Comparison (Unverified — Must Benchmark in PoC)

| Dimension | Option 1: Two-Leg PSTN Bridge (Click-to-Call) | Option 2: In-App VoIP (WebRTC/SIP) SDK |
| :--- | :--- | :--- |
| **Flutter SDK Dependency** | **None** (pure REST + WebSocket status updates in Flutter). Works identically on Android & iOS. | **High Risk**: Many Indian cloud telephony vendors lack official, actively maintained Flutter WebRTC/SIP SDKs (often requiring custom native Kotlin/Swift wrappers around Android/iOS SDKs or generic SIP/WebRTC stacks). |
| **Voice Quality on Office Wi-Fi** | Voice runs over cellular PSTN (resilient to Wi-Fi jitter), though requires cellular coverage at desk or office IP-phone Leg A. | Depends heavily on office Wi-Fi stability and firewall/UDP NAT traversal. |
| **OS Background & Call Handling** | Handled natively by device phone app for Leg A audio. | Requires iOS CallKit + PushKit and Android ConnectionService/Foreground Service maintenance across OS versions. |
| **Per-Minute Cost** | **Double-leg PSTN billing** (Leg A + Leg B minutes charged simultaneously). | Single PSTN leg billing (+ VoIP/WebRTC media minute fee, if charged). |
| **DoT Toll-Bypass Compliance Risk** | Generally standard across licensed Indian cloud telephony providers when domestic DID bridges two Indian PSTN endpoints. | **Requires strict legal/vendor verification**: VoIP-to-PSTN interconnect across public internet in India is tightly regulated under DoT Unified License / OSP norms. |

---

## 4. Open Feasibility Items & Verification Checklist

### 4.1 Indian Calling & Telecom Regulatory Restrictions (TRAI / DoT)
- [ ] **Toll-Bypass & Interconnection Rules (DoT)**: Verify with legal counsel and the chosen provider how outbound calls triggered by cloud APIs comply with DoT Unified License / OSP guidelines (especially if considering WebRTC-to-PSTN vs pure PSTN bridging).
- [ ] **Entity KYC & Onboarding Lead Time**: Indian telecom KYC (COI, GST, PAN, authorized signatory letter, physical office address verification for DID allocation) can take 1–3 weeks; validate timeline and documentation.
- [ ] **DND / NDNC & TRAI TCCCPR Compliance**: Verify how transactional/service calls to inquired leads are permitted versus promotional cold calls to DND-registered numbers. Determine whether customer inquiry consent timestamps in our CRM satisfy provider DND override/exemption rules, and whether DLT registration is needed for any pre-call/post-call SMS notifications.
- [ ] **Caller ID (CLI) & Spam Labeling**: Verify dedicated vs pooled virtual DIDs, Truecaller/carrier spam-flagging risk, and whether regional DID prefixes (e.g., `022`, `020`, `080`) improve customer pickup rates.
- [ ] **Call Recording Disclosure**: Verify exact wording/language requirements (English/Hindi/Marathi) for the automated pre-bridge recording announcement.

### 4.2 Flutter SDK & Mobile Platform Compatibility
- [ ] **If evaluating Option 2 (In-App VoIP)**: Verify whether candidate providers offer an official Flutter plugin supporting Dart 3 / Flutter 3.50+, Android API 35+, and recent iOS SDKs—or whether wrapping native Android/iOS WebRTC SDKs is viable.
- [ ] **If choosing Option 1 (Click-to-Call)**: Verify UX latency between tapping "Call" in Flutter and Leg A ringing on the salesperson's device (`< 3–5 seconds` acceptable?), plus how Leg A auto-identification works so the salesperson immediately knows it is the BuildGuard bridged call.

### 4.3 Recording APIs & Audio Quality
- [ ] **Dual-Channel (Stereo) Recording Support**: Verify whether the provider outputs stereo recordings (channel 1 = salesperson, channel 2 = customer). *Impact*: Stereo virtually eliminates speaker-attribution errors in the AI price-mismatch pipeline.
- [ ] **Audio Format & Sample Rate**: Verify codec/format (`WAV` vs `MP3`, `8kHz` vs `16kHz`), file size limits, and whether recordings are immediately ready on call end or delayed by minutes.
- [ ] **Secure Retrieval & Retention**: Verify authenticated download URLs (Bearer token or signed temporary URLs) and vendor auto-deletion SLA once BuildGuard AI confirms archival into our private S3 bucket.

### 4.4 Webhooks & Reliability
- [ ] **Granular Event Delivery**: Verify webhook availability for `initiated`, `ringing`, `leg_a_answered`, `leg_b_answered`, `completed`, `busy`, `no_answer`, `failed`, and `recording_ready`.
- [ ] **Cryptographic Signature Verification**: Verify whether webhooks support HMAC-SHA256 signatures (or mutual TLS / static IP allowlisting) to prevent spoofed call statuses.
- [ ] **Retry & Out-of-Order Guarantees**: Verify provider retry schedule on `5xx` and availability of a fallback CDR REST API for reconciliation.

### 4.5 Real-Time Audio Streaming Availability
- [ ] **Live Media Streams (WebSockets)**: Verify whether the provider supports real-time bidirectional/unidirectional audio streaming (similar to Media Streams) to Indian servers, codec format (`PCMU 8kHz` vs `PCM 16kHz`), latency, and cost premium.
- [ ] **Architectural Impact**: Phase 6 baseline uses **post-call batch processing** (cheaper, simpler, higher ASR accuracy via full-context models). Real-time streaming is deferred unless PoC confirms low latency, reasonable cost, and business value for live supervisor alerts.

### 4.6 Pricing & Commercial Feasibility (Quotes Required)
- [ ] **Fixed Costs**: Monthly subscription, per-agent seat fee, dedicated DID rental per city/project, concurrent channel fees.
- [ ] **Variable Call Costs**: Per-minute/per-pulse (e.g., 60s pulse) billing—explicitly model **2x leg cost** if using Click-to-Call PSTN bridging.
- [ ] **Add-On Costs**: Recording storage fees, real-time streaming surcharge, and combined ASR + LLM cost per 1,000 call minutes.
- [ ] **Target Unit Economics Benchmark**: Estimate total monthly calling + AI cost per active salesperson (assuming e.g. 1,500–3,000 call minutes/month) to confirm builder SaaS pricing viability.

### 4.7 Office Network Authorization Edge Cases
- [ ] **Dynamic Broadband IPs**: Many Indian builder site offices (especially temporary project sample-flat offices) use JioFiber/Airtel broadband with dynamic public IPs rather than leased lines with static IPs. Verify during pilot whether an office VPN gateway (WireGuard router) or lightweight office LAN attestation service is needed alongside IP CIDR allowlisting.

---

## 5. Phase 5A PoC Go / No-Go Criteria

Before writing production calling code in Phase 5B, the engineering spike must demonstrate on a real sandbox account with Indian `+91` numbers:
1. Successful API-initiated call reaching an Indian SIM phone within `< 5s` ring latency.
2. Customer hears automated recording announcement prior to speech bridging.
3. Signed webhook received within `< 30s` of call termination containing retrievable recording audio.
4. Sample Hindi/Marathi/English test call passes through candidate ASR with accurate speaker attribution and recognizable `₹50 lakh` vs `₹60 lakh` price extraction.
5. Legal/compliance sign-off on chosen calling mode (`Click-to-Call` vs `VoIP`) and DND handling.
