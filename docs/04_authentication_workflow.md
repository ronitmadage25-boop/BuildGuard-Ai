# BuildGuard AI — Authentication & Identity Workflow

## 1. Core Security Principles

- **No Public Self-Registration**: Public signup routes (`/register`, `/signup`) do not exist on web or mobile.
- **Controlled Provisioning**: A builder organization (`company`) and its initial `COMPANY_ADMIN` are provisioned securely out-of-band; all subsequent staff accounts are created/invited by an authenticated `COMPANY_ADMIN`.
- **Strong Cryptography**:
  - Passwords hashed with **Argon2id** (unique per-user cryptographic salt, tuned memory/time cost per OWASP recommendations).
  - High-entropy opaque activation, reset, and refresh tokens stored **only as SHA-256 hashes** in PostgreSQL.
  - Short-lived signed **JWT access tokens** (`15 minutes` TTL) paired with rotating **refresh tokens** (`7–30 days` TTL depending on client policy, bound to a token family).
- **Mandatory Admin MFA**: Every `COMPANY_ADMIN` must enroll and verify **TOTP MFA** (RFC 6238 authenticator app + hashed backup codes) to access the Admin Web Dashboard or Admin Mobile Interface.
- **Immediate Revocation**: Disabled accounts lose access immediately across both active JWTs and refresh tokens.

---

## 2. Account Provisioning & Activation Flows

### 2.1 Initial Builder & First Admin Provisioning
Because there is no public registration, onboarding a new builder tenant follows a secure bootstrap workflow:
1. Operations/deployment tooling runs an authenticated provisioning command (`bootstrap-tenant`) creating the `companies` record, initial `authorized_networks` placeholders (optional), and the first `COMPANY_ADMIN` user in `PENDING_ACTIVATION` state.
2. The system generates a single-use, time-limited activation token (`24h` expiry), stores its SHA-256 hash in `user_activations`, and sends a secure activation link out-of-band to the verified builder owner's email.
3. The first administrator opens the link, sets a strong password (hashed via Argon2id), **enrolls in TOTP MFA** (scanning QR code and verifying initial OTP + saving hashed recovery codes), and transitions to `ACTIVE`.

### 2.2 Employee Creation & Onboarding by Admin
1. Authenticated `COMPANY_ADMIN` creates an employee (`SALESPERSON` or additional `COMPANY_ADMIN`) with full name, corporate email, phone number (required for business calling leg/profile), and role.
2. Backend creates the `users` record (`status = PENDING_ACTIVATION`, random unusable password hash, unique `company_id`) and issues a single-use activation token (`24h` expiry).
3. Activation notification is delivered via email (and/or SMS deep link).
4. User opens the activation link (web activation page or Flutter deep link), enters the activation code/token, sets their Argon2id password, and—if `role == COMPANY_ADMIN`—completes mandatory MFA enrollment before receiving full tokens.

```mermaid
sequenceDiagram
    actor Admin as Builder Admin
    participant Web as Admin Web / Mobile
    participant API as FastAPI Auth Service
    participant DB as PostgreSQL
    participant Mail as Email / Notification Gateway
    actor Emp as Invited Employee

    Admin->>Web: Create employee (name, email, phone, role)
    Web->>API: POST /api/v1/admin/users
    API->>DB: Insert User (status = PENDING_ACTIVATION) & Hashed Activation Token
    API->>Mail: Send single-use activation link (24h TTL)
    Mail-->>Emp: Receive activation link

    Emp->>API: POST /api/v1/auth/activate (token, new_password)
    API->>DB: Validate token hash & expiry; hash password with Argon2id
    alt role == COMPANY_ADMIN
        API-->>Emp: Return MFA Enrollment Challenge (TOTP Secret + QR URI)
        Emp->>API: POST /api/v1/auth/mfa/enroll/verify (totp_code)
        API->>DB: Save encrypted TOTP secret + hashed backup codes; set status = ACTIVE
    else role == SALESPERSON
        API->>DB: Mark token used; set user status = ACTIVE
    end
    API-->>Emp: Account Activated (Redirect to Login)
```

---

## 3. Login, MFA & Session Lifecycle

### 3.1 Standard & Admin MFA Login Flow
1. Client submits `email`, `password`, and `client_type` (`WEB_ADMIN` or `MOBILE_APP`) plus `device_id`.
2. Backend validates user existence, `status == ACTIVE`, company active state, rate limits / progressive lockout, and verifies password with Argon2id (constant-time comparison; generic `"Invalid credentials"` error on failure to prevent account enumeration).
3. If `client_type == WEB_ADMIN` and `user.role != COMPANY_ADMIN`, reject login (`403 Forbidden`) immediately.
4. If `user.role == COMPANY_ADMIN`:
   - Backend issues a short-lived (`5 min`) single-purpose `mfa_challenge_token` instead of full session tokens.
   - User submits 6-digit TOTP code (or single-use recovery code).
   - On success, backend issues full session credentials (`access_token` + `refresh_token`).
5. If `user.role == SALESPERSON`:
   - Backend issues `access_token` + `refresh_token` directly (with optional admin-configurable MFA for salespersons in future).

### 3.2 Token Strategy & Storage Security

| Token / Artifact | Format & TTL | Storage on Web Admin | Storage on Flutter Mobile | Server State |
| :--- | :--- | :--- | :--- | :--- |
| **Access Token** | Signed JWT (`EdDSA` or `RS256`), `15 min` TTL. Claims: `sub`, `company_id`, `role`, `tv` (`token_version`), `mfa`, `jti`, `client_type`. | In-memory JS state only (never `localStorage`) | `flutter_secure_storage` (Android Keystore / iOS Keychain) | Stateless signature verification + Redis check against `revoked_tv:{user_id}` |
| **Refresh Token** | 256-bit CSPRNG opaque token, `7d` (Web) / `14d` (Mobile) TTL | `HttpOnly`, `Secure`, `SameSite=Strict` cookie | `flutter_secure_storage` | SHA-256 hash stored in `refresh_sessions` with `family_id`, `parent_id`, `revoked_at` |

### 3.3 Refresh Token Rotation & Reuse Detection
- Each `POST /api/v1/auth/refresh` exchanges the current refresh token for a **brand-new** refresh token + access token and marks the old token as rotated (`used_at`).
- **Theft / Replay Detection**: If an already-used refresh token is presented again, the server detects potential token theft, **revokes the entire `family_id` session chain**, increments `token_version` (or forces re-login), and writes a `CRITICAL` security audit log!

```mermaid
sequenceDiagram
    participant Client as Web / Flutter Client
    participant Auth as FastAPI Auth Service
    participant Redis as Redis Cache
    participant DB as PostgreSQL

    Client->>Auth: POST /api/v1/auth/refresh (refresh_token)
    Auth->>DB: Lookup SHA-256(refresh_token) in refresh_sessions
    alt Token Valid & Unused & User ACTIVE
        Auth->>DB: Mark old token used; insert child token in same family_id
        Auth-->>Client: New Access JWT + New Refresh Token
    else Token Already Rotated (Reuse Detected!)
        Auth->>DB: Revoke ENTIRE token family_id & log SECURITY_ALERT
        Auth->>Redis: Invalidate active user token_version
        Auth-->>Client: HTTP 401 Session Compromised - Re-login Required
    else User Disabled (status == DISABLED)
        Auth->>DB: Revoke all sessions for user_id
        Auth-->>Client: HTTP 403 Account Disabled
    end
```

---

## 4. Account Deactivation & Instant Revocation

When an employee leaves or violates policy, a `COMPANY_ADMIN` triggers `POST /api/v1/admin/users/{id}/disable`:
1. PostgreSQL transaction updates `users.status = 'DISABLED'`, increments `users.token_version += 1`, sets `revoked_at = NOW()` on all active `refresh_sessions` for that user, and writes an `audit_logs` entry.
2. Backend publishes `min_token_version:{user_id} = new_version` to Redis (with TTL >= max access token lifetime, e.g., `20 min`) and disconnects any active WebSocket connections for `user_id`.
3. On the very next API call (even with a non-expired JWT), middleware validates `jwt.tv >= redis_or_db_token_version` and rejects the request with `401`/`403`.
4. **Effect on Calling**: If the disabled salesperson attempts a business call or has an ongoing session, no further calls can be initiated and the Flutter app clears local secure storage and returns to the login screen.

---

## 5. Password Recovery & Admin MFA Reset Workflow

### 5.1 Self-Service Password Recovery
1. User requests `POST /api/v1/auth/forgot-password` with email; backend always returns a generic `202 Accepted` response (preventing email enumeration).
2. If user exists and is `ACTIVE`, backend creates a short-lived (`15 min`) single-use reset token (SHA-256 hashed in DB) and dispatches a reset link via email.
3. User submits reset token + new password (validated against complexity policy and not identical to current password).
4. **Critical MFA Protection**: For `COMPANY_ADMIN`, resetting the password does **not** bypass MFA—the admin must still complete TOTP verification on next login.
5. Password change immediately increments `token_version` and revokes all existing refresh sessions across all devices.

### 5.2 Lost Admin MFA Device Recovery
- During initial MFA enrollment, admins receive 8 single-use 12-character alphanumeric recovery codes (stored salted/hashed).
- If both the TOTP device and backup codes are lost:
  - A second verified `COMPANY_ADMIN` in the same company can trigger an audited MFA reset (requiring re-authentication + their own MFA challenge), OR
  - For a sole company admin, an out-of-band identity-verified support procedure issues a temporary `MFA_RESET` token requiring re-enrollment before dashboard access resumes.
