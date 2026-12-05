# BuildGuard AI — Product Requirements Document

## 1. Product Vision & Problem Statement

**BuildGuard AI** is a production-oriented real estate Customer Relationship Management (CRM), inventory management, and AI-powered sales integrity platform designed for real estate builders and property developers in India.

In Indian residential and commercial real estate sales, builders frequently suffer from revenue leakage, compliance risk, and customer mistrust caused by decentralized sales processes:
- **Unauthorized Price Inflation & Side Commissions**: A builder approves a flat at ₹50,00,000 (₹50 lakh), while a salesperson verbally quotes ₹60,00,000 (₹60 lakh) to extract an unauthorized margin or off-record commission.
- **Unstructured & Siloed Customer Data**: Leads reside in personal spreadsheets or personal phones, resulting in lost follow-ups and zero accountability when employees leave.
- **Opaque Inventory & Construction Tracking**: Sales teams quote outdated availability or inconsistent unit pricing when projects, towers, floors, and units are not governed by a single source of truth.
- **Unmonitored Business Calls**: Builders lack visibility into what is promised verbally on sales calls, while overly intrusive phone monitoring violates employee privacy on personal calls.

**BuildGuard AI** solves this by uniting a strictly governed real estate CRM and inventory system with office-network-authorized business calling and multilingual AI price-integrity analysis, while enforcing **human-in-the-loop review** before any misconduct conclusion is drawn.

---

## 2. Target Users & Platform Interfaces

| Persona | Primary Responsibilities | Application Interface(s) |
| :--- | :--- | :--- |
| **Builder Administrator (`COMPANY_ADMIN`)** | Manages company staff, projects, flat inventory, approved prices, construction progress, bookings, call reviews, mismatch alerts, and analytics. | **Admin Web Dashboard** (React, TypeScript, Vite, Tailwind CSS) and **Admin Mobile Interface** (Flutter/Dart) |
| **Salesperson (`SALESPERSON`)** | Manages assigned leads, captures customer requirements, views approved prices, schedules site visits, uploads media, conducts authorized business calls, and updates deal progress. | **Salesperson Mobile Interface** (same Flutter/Dart application, switched dynamically via server-verified role) |
| **Customer (External)** | Receives sales calls regarding property inquiries, pricing, and site visits. | **Standard SIM / PSTN Phone Call** (no app or internet connection required) |

```mermaid
flowchart TD
    Admin["Builder Administrator"] -->|"Full Management & Review"| WebApp["Admin Web Dashboard (React / TypeScript / Vite / Tailwind)"]
    Admin -->|"Mobile Oversight & Alerts"| FlutterApp["Unified Flutter Mobile App"]
    Sales["Salesperson"] -->|"Field CRM & Office-Gated Calls"| FlutterApp
    FlutterApp -->|"Server-Verified Role Routing"| API["FastAPI Backend"]
    WebApp -->|"Admin APIs & WebSockets"| API
    API -->|"Office-Authorized Call Trigger"| Telephony["Indian Cloud Telephony Provider"]
    Telephony -->|"Ordinary PSTN / SIM Call"| Customer["Customer Phone (No App Needed)"]
    Telephony -->|"Recording & CDR Webhook"| API
    API -->|"Async Multilingual Analysis"| AIEngine["AI Engine (Hindi / Marathi / English)"]
    AIEngine -->|"Price Mismatch Alert (Pending Review)"| Admin
```

---

## 3. Core Functional Requirements

### 3.1 Builder Administrator Features (Web & Mobile)

| ID | Feature | Detailed Requirements |
| :--- | :--- | :--- |
| `FR-ADMIN-01` | **Dashboard & Analytics** | KPI cards for active leads, site visits, pending bookings, inventory availability by project, call volume, and open price-mismatch alerts. |
| `FR-ADMIN-02` | **Employee Account Management** | Create/invite salesperson and co-admin accounts, assign territories/projects, activate/deactivate accounts (immediate access revocation), and reset credentials. |
| `FR-ADMIN-03` | **Customer Registration & Excel Import** | Register customers manually or bulk-import `.xlsx`/`.csv` lead sheets with column validation, duplicate detection, and row-level error reporting. |
| `FR-ADMIN-04` | **Lead Assignment & Reassignment** | Assign leads to salespersons, reassign inactive or conflicted leads with full ownership audit trail, and view lead pipeline stages. |
| `FR-ADMIN-05` | **Inventory Hierarchy Management** | Manage `Project -> Building/Tower -> Floor -> Flat/Unit` hierarchy including carpet/built-up area, configuration (e.g., 2 BHK, 3 BHK), facing, and availability status (`AVAILABLE`, `HOLD`, `BOOKED`, `SOLD`, `BLOCKED`). |
| `FR-ADMIN-06` | **Approved Property Pricing** | Define and update official approved base price and structured charges (floor rise, parking, statutory estimates) per flat or unit category, retaining full immutable price-revision history. |
| `FR-ADMIN-07` | **Construction Progress Tracking** | Log milestone updates per project/building/floor with completion percentages, dated notes, and progress photographs stored in S3-compatible storage. |
| `FR-ADMIN-08` | **Booking Approval Workflow** | Review deal submissions from salespersons, compare submitted deal value against the approved flat price, and approve or reject bookings with mandatory remarks. |
| `FR-ADMIN-09` | **Business Call History & Recordings** | Search, filter, and stream centrally retained company business call recordings (read-only/non-deletable by salespersons) with full call metadata (caller, customer, duration, network status). |
| `FR-ADMIN-10` | **AI Transcription & Summaries** | View time-aligned multilingual transcripts (Hindi, Marathi, English), speaker labels (`Salesperson` vs `Customer`), structured conversation summaries, and extracted customer requirements. |
| `FR-ADMIN-11` | **Price Mismatch Alerts & Human Review** | Receive real-time alerts when extracted quoted prices deviate from approved flat prices (e.g., ₹50 lakh approved vs ₹60 lakh quoted), play back the exact audio timestamp, and record human disposition before any action. |
| `FR-ADMIN-12` | **Employee Performance Reports** | Evaluate conversion rates, follow-up timeliness, site visits completed, call duration/outcomes, and pricing-compliance adherence per salesperson. |
| `FR-ADMIN-13` | **Notifications & Audit Logs** | In-app/push/WebSocket notifications for alerts and approvals, plus immutable, searchable audit logs of sensitive actions (price changes, lead reassignments, logins, alert reviews). |

### 3.2 Salesperson Features (Flutter Mobile App)

| ID | Feature | Detailed Requirements |
| :--- | :--- | :--- |
| `FR-SALES-01` | **Role-Based Secure Login** | Authenticate with corporate credentials; mobile UI automatically renders the Salesperson workspace based on server-verified role. |
| `FR-SALES-02` | **Assigned Customers & Lead Registration** | View only assigned customers and register new walk-in or referral leads (auto-assigned to the registering salesperson unless restricted by company policy). |
| `FR-SALES-03` | **Customer Requirements & Budget** | Capture structured preferences: budget range in INR, preferred BHK/configuration, project/location preference, possession timeline, and financing/loan readiness. |
| `FR-SALES-04` | **Available Properties & Approved Prices** | Browse real-time flat availability and official approved prices (strictly read-only) so accurate quotes can be shared with buyers. |
| `FR-SALES-05` | **Site Visit Scheduling** | Schedule, reschedule, check-in, and complete site visits linked to specific projects/flats and customers. |
| `FR-SALES-06` | **Follow-Up Management** | Create and complete scheduled follow-up reminders with call/meeting outcome notes. |
| `FR-SALES-07` | **Deal Status Updates** | Move assigned opportunities through pipeline stages (`NEW`, `CONTACTED`, `SITE_VISIT_SCHEDULED`, `VISITED`, `NEGOTIATION`, `BOOKING_REQUESTED`, `LOST`) and submit booking requests for Admin approval. |
| `FR-SALES-08` | **Image Uploads** | Upload site visit photos, KYC/booking form snapshots (where applicable), or property inspection photos directly to private S3 storage via pre-signed URLs. |
| `FR-SALES-09` | **Office-Authorized Business Calling** | Initiate business calls to assigned customers directly inside the Flutter app; permitted **only** when the backend verifies the request originates from an authorized company office network. |
| `FR-SALES-10` | **Own Call History & Performance** | Review personal business call logs, recordings/summaries (if company policy allows), follow-up adherence, and personal conversion metrics. |

---

## 4. Strict Functional Boundaries & Integrity Rules

1. **No Public Sign-Up**: Neither web nor mobile exposes public registration; accounts are provisioned only by authorized administrators or initial company bootstrap.
2. **Salesperson Prohibitions**:
   - Cannot create, edit, or delete approved flat prices.
   - Cannot view unassigned customers or another salesperson's private leads, notes, call logs, or performance metrics.
   - Cannot delete centrally retained business call recordings or transcripts.
   - Cannot modify roles, invite employees, or alter office-network calling policies.
3. **Personal Call Privacy Boundary**: BuildGuard AI only orchestrates and records calls initiated through the platform's business calling workflow on an authorized office network. Personal calls placed via the device's native SIM dialer are **never** accessed, intercepted, or recorded.
4. **Human Review Before Fraud Conclusions**: AI price-mismatch alerts are strictly surfaced as **potential mismatches** (`PENDING_REVIEW`) alongside audio and transcript evidence. Automated punitive action or definitive fraud labeling without administrator verification is prohibited.
5. **Network Separation**: Non-calling CRM features (lead lookup, site visit check-ins, image uploads, deal updates) remain fully operational over mobile data/cellular networks. Only business call initiation is gated by office-network verification.

---

## 5. Non-Functional Requirements

| Category | Target / Requirement |
| :--- | :--- |
| **Tenant Isolation** | Hard logical isolation by `company_id` across all database queries, S3 object prefixes, WebSocket rooms, and background jobs. |
| **Authentication Security** | Argon2id password hashing, short-lived JWT access tokens, rotating hashed refresh tokens, and mandatory Admin MFA. |
| **Currency Precision** | Exact monetary arithmetic using integer paise (`BIGINT`) or `NUMERIC(14, 2)` in INR (`₹`); zero IEEE-754 floating-point storage for prices. |
| **Multilingual Support** | AI transcription and extraction must handle English, Hindi, Marathi, and natural code-switching (Hinglish / Marathinglish) plus Indian numbering (`lakh`, `crore`). |
| **Auditability** | Immutable audit log entries for all authentication events, inventory price changes, booking decisions, calling attempts, and alert reviews. |
| **Availability & Latency** | Core CRM APIs p95 response `< 300ms`; call recordings processed asynchronously within `< 2–5 minutes` post-call (subject to telephony webhook delivery and ASR benchmark verification). |
| **Privacy & Compliance** | Explicit call-recording notifications to both employees and customers; alignment with India's Digital Personal Data Protection (DPDP) Act, 2023 principles of purpose limitation, consent/notice, and retention control. |
