# BuildGuard AI — User Roles & Permissions Architecture

## 1. Access Control Model

BuildGuard AI combines **three layered authorization controls**:
1. **Tenant Isolation (`company_id`)**: Every user belongs to exactly one builder organization (`company_id`). Cross-company data visibility is strictly impossible in application APIs.
2. **Role-Based Access Control (`role`)**: Coarse-grained functional privileges derived exclusively from the server database (`COMPANY_ADMIN` or `SALESPERSON`).
3. **Object-Level Ownership & Interface Policy**: Fine-grained record checks (e.g., a salesperson can only access customers assigned to `user.id`, and only `COMPANY_ADMIN` can authenticate into the Admin Web Dashboard).

> **Note on Initial Provisioning**: A privileged operational CLI/bootstrap mechanism (`PLATFORM_PROVISIONER` out-of-band operator) creates the initial builder tenant and its first `COMPANY_ADMIN`. There is no shared super-admin UI inside builder tenants unless explicitly operated for platform support under audited break-glass controls.

---

## 2. Role Definitions

| Role Identifier | Target User | Allowed Interfaces | Summary Scope |
| :--- | :--- | :--- | :--- |
| `COMPANY_ADMIN` | Builder / Sales Head / Project Admin | Admin Web Dashboard & Flutter Mobile App (Admin Shell) | Full control over their own company's users, inventory, approved prices, CRM leads, bookings, call recordings, AI reviews, analytics, and office network rules. |
| `SALESPERSON` | Sales Executive / Field Agent | Flutter Mobile App (Salesperson Shell) **only** | Scoped to assigned leads, customer registration, requirement capture, read-only inventory & approved prices, site visits, follow-ups, deal updates, image uploads, office-gated business calls, and own call/performance history. |

---

## 3. Comprehensive Permission Matrix

Legend: **Full** = Create/Read/Update/Archive within company | **Read** = Read-only | **Own** = Scoped to records assigned/created by self | **None** = Explicitly denied (`HTTP 403 Forbidden`)

| Capability / Resource | `COMPANY_ADMIN` | `SALESPERSON` | Enforcement Notes & Invariants |
| :--- | :--- | :--- | :--- |
| **Admin Web Dashboard Access** | Allowed (MFA Required) | **Denied** | Login/session issuance for web-admin client rejects `SALESPERSON` role. |
| **Flutter Mobile App Access** | Allowed (Admin Shell, MFA Required) | Allowed (Salesperson Shell) | Role returned by `/auth/me` dictates UI shell; backend enforces every call. |
| **Company Settings & Authorized Networks** | Full | **None** | Salespersons cannot view or modify allowed office IP ranges / network policies. |
| **Employee Accounts (Create / Invite / Disable / Role Change)** | Full | **None** | Salespersons cannot create users, disable peers, or elevate their own privileges. |
| **Customers & Leads (View / Edit)** | Full (All company leads) | **Own** (Assigned + self-registered) | Unassigned leads or other employees' leads return `403` / `404`. |
| **Customer Registration (Single)** | Allowed | Allowed | Salesperson-registered leads auto-assign to self (unless company config routes to pool). |
| **Customer Excel Bulk Import** | Full | **None** | Bulk imports and reassignment remain admin-controlled. |
| **Lead Assignment & Reassignment** | Full | **None** | Only Admins assign or transfer leads between salespersons. |
| **Projects, Buildings, Floors, Flats (Structure & Status)** | Full | **Read** | Salespersons see availability (`AVAILABLE`, `HOLD`, `BOOKED`, `SOLD`) without structural edit rights. |
| **Approved Property Pricing** | Full (Audited versioned updates) | **Read** (Strictly non-editable) | All `POST`/`PATCH`/`DELETE` price endpoints reject `SALESPERSON`. |
| **Construction Progress Updates** | Full (Create/Update/Media) | **Read** | Salespersons can view construction status/photos to inform buyers. |
| **Site Visits & Follow-Ups** | Full (Company-wide visibility) | **Own** (For assigned customers) | Salespersons create/update visits and follow-ups on assigned leads only. |
| **Deal Stage Updates & Booking Requests** | Full (Can update & override) | **Own** (Update stage & submit booking request) | Salespersons submit booking requests; they cannot approve their own bookings. |
| **Booking Approval / Rejection** | Full | **None** | Only Admins approve bookings and lock unit status to `BOOKED`/`SOLD`. |
| **Image Uploads (Site Visit / Deal Media)** | Full | **Own** (Attach to assigned leads/visits) | Uploaded via server-authorized pre-signed S3 PUT URLs; cannot delete retained compliance evidence. |
| **Initiate In-App Business Call** | Allowed (if office-network eligible) | **Own** (Assigned customers only + **Office Network Required**) | Backend checks assignment AND authorized office network before calling provider. |
| **Business Call History & Recording Playback** | Full (All company calls) | **Own** (Own calls only; configurable policy) | Strictly read-only playback via short-lived pre-signed URLs. |
| **Delete Centrally Retained Call Recordings** | **None** (Immutable retention policy; archival only by compliance workflow) | **None** | Prevents tampering with sales evidence by either salespersons or compromised sessions. |
| **AI Transcripts & Summaries** | Full (All company calls) | **Own** (Summary/transcript of own calls if enabled by company; never mismatch alerts) | Mismatch alerts and integrity scoring remain Admin-only unless Admin explicitly shares clarification request. |
| **Price Mismatch Alerts & Human Review** | Full (Review, Dismiss, Escalate) | **None** | Salespersons cannot view, edit, or dismiss price-mismatch alerts against themselves or peers. |
| **Employee Performance Reports** | Full (All employees + comparisons) | **Own** (Own KPIs only) | Peer comparison and integrity scorecards are Admin-only. |
| **Audit Logs** | **Read** (Immutable, company-scoped) | **None** | Append-only logs cannot be edited or deleted by any app role. |

---

## 4. Authorization Enforcement Pipeline

Every protected FastAPI endpoint executes a deterministic authorization chain before executing domain logic:

```mermaid
flowchart TD
    Req["Incoming API / WebSocket Request"] --> TokenCheck["1. Verify JWT Signature, Expiry & Token Version"]
    TokenCheck -->|"Invalid / Expired"| Err401["HTTP 401 Unauthorized"]
    TokenCheck -->|"Valid"| ActiveCheck["2. Verify User Status == ACTIVE & Company == ACTIVE"]
    ActiveCheck -->|"Disabled / Suspended"| Err403A["HTTP 403 Account Disabled"]
    ActiveCheck -->|"Active"| MFACheck{"3. Is User COMPANY_ADMIN?"}
    MFACheck -->|"Yes & MFA Not Verified"| Err403B["HTTP 403 MFA Required"]
    MFACheck -->|"No or MFA Verified"| RoleCheck["4. Check Endpoint Role & Client Policy"]
    RoleCheck -->|"Role Mismatch"| Err403C["HTTP 403 Insufficient Privileges"]
    RoleCheck -->|"Authorized Role"| TenantScope["5. Bind company_id Exclusively from Auth Context"]
    TenantScope --> ObjectCheck{"6. Resource Requires Ownership Check?"}
    ObjectCheck -->|"SALESPERSON & Not Assigned"| Err403D["HTTP 403 / 404 Record Not Accessible"]
    ObjectCheck -->|"Admin or Assigned Owner"| NetCheck{"7. Business Calling Initiation?"}
    NetCheck -->|"Yes & Not on Office Network"| Err403E["HTTP 403 Office Network Required"]
    NetCheck -->|"No or Office Network Verified"| Execute["Execute Domain Service & Audit Log"]
```

---

## 5. Non-Bypassable Security Invariants

1. **Zero Client-Trusted Claims**: The server never reads `company_id`, `role`, or `user_id` from request headers, query parameters, or JSON payloads for authorization—only from the verified authentication token backed by active-state checks.
2. **Immediate Deactivation Effect**: When an administrator disables an employee (`status = DISABLED`), the backend increments `token_version`, revokes all refresh sessions, and writes a short-TTL revocation marker to Redis so even unexpired JWT access tokens are immediately rejected on the next request.
3. **Immutable Evidence Preservation**: Centrally stored business call recordings and audit logs do not expose `DELETE` endpoints to salespersons (and even admins cannot hard-delete active evidentiary recordings during the retention period).
4. **Privilege Escalation Prevention**: Only `COMPANY_ADMIN` can assign roles, and an admin cannot grant a role higher than `COMPANY_ADMIN`. Self-registration and role self-update paths do not exist.
