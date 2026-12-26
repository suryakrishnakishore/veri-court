---
name: auth-rbac
description: Use for authentication, sessions, cookies, CSRF, password handling, login rate limiting, invitations, roles and permissions, and cross-tenant authorization in VeriCourt. Load before writing or changing any auth endpoint, dependency, permission check, or access-control test.
---

# Auth and RBAC rules for VeriCourt

Rules and decisions live here; library syntax comes from Context7 (FastAPI, argon2-cffi or pwdlib,
redis-py asyncio, Pydantic v2).

## 1. Model

Invite-only, server-side sessions, one organisation per user in M1a (memberships table exists so
this can relax later). No public signup. The first owner is created by CLI. Everything outside
`vericourt/identity/` sees only a `Principal(user_id, org_id, role, session_id)`; this keeps the
implementation swappable for an external provider (e.g. Cognito) later.

## 2. Passwords

- argon2id via a maintained library (decide with Context7: argon2-cffi or pwdlib[argon2]). At least
  OWASP minimum (m=19 MiB, t=2, p=1); library defaults are fine if they meet it. Use `check_needs_rehash`
  and upgrade the hash on successful login.
- Hashing and verifying are CPU heavy: run in a thread pool, bounded by a semaphore. Never on the event
  loop.
- Policy: min 12 characters, max 128, no composition rules, reject password equal to the email.
- Unknown email: still run a dummy verify so timing does not reveal whether the account exists.
- Passwords are never logged, returned, stored in events, or placed in exceptions.

## 3. Sessions

- Token: `secrets.token_urlsafe(32)`. Store only SHA-256(token) (bytea, unique). The raw token exists
  only in the cookie.
- Fresh session on every login (no fixation). Logout revokes the row. Password change revokes all other
  sessions. Deactivating a member revokes all their sessions at once.
- Idle timeout and absolute timeout from settings (defaults 120 min / 12 h). Update `last_seen_at` at most
  once per minute (no write per request).
- Time comes from an injectable `Clock`; tests never sleep.
- A session is valid only if: not revoked, not expired (idle and absolute), membership is_active.

## 4. Cookie

- HttpOnly, SameSite=Lax, Path=/, no Domain. Secure=True everywhere except APP_ENV=dev (browsers treat
  localhost specially). Name: `__Host-vc_session` when Secure, `vc_session` in dev.
- Logout deletes it with identical attributes.
- CORS: explicit origins from settings, `allow_credentials=True`, explicit headers/methods. Never `*`.

## 5. CSRF

For an unsafe method (POST, PUT, PATCH, DELETE):
1. If an `Origin` header is present it must be in the allowed origins.
2. If a session cookie is present the `X-CSRF-Token` header must equal the session's csrf token
   (random per session, returned by login and `/auth/me`).
Failures return 403 `csrf_failed`. Login and accept-invitation also check Origin. Safe methods never
change state.

## 6. Rate limiting (Redis)

- Login failures: per normalised email (default 5 / 15 min) and per client IP (default 20 / 15 min).
  Exceeding returns 429 `rate_limited` with `Retry-After`. No permanent lockout (it is a DoS tool).
- Atomic increment+expiry (pipeline or Lua). Keys never contain the raw email: use a hash.
- If Redis is unavailable the login limiter FAILS CLOSED (503), documented in the ADR.
- Client IP is `request.client.host` unless `TRUSTED_PROXY_COUNT > 0`, then the correct hop of
  X-Forwarded-For. Never trust XFF by default.
- The limiter is behind a small interface so it can be unit tested with an in-memory fake.

## 7. Login behaviour

- Wrong password, unknown email, inactive membership: identical 401 `invalid_credentials`, identical body.
- Success: new session, Set-Cookie, body = user, org, role, csrf token. Write `login_success`
  security event. Failures write `login_failure` (user id if known, else sha256 of the email).
- Failure counters reset on success.

## 8. Invitations

- Only owners invite; invited role is one of advocate, junior, viewer (never owner).
- Token like a session token, stored hashed, single use, expires (default 7 days), revocable.
  M1a has no email sending: the raw token is returned once in the create response and never logged.
- Accepting: validates token, expiry, unused; creates user + membership atomically; starts no session
  (user then logs in). One pending invitation per (org, email).

## 9. Roles and permissions

Permissions are an enum; the role -> permission matrix is ONE data structure in ONE file and has a
snapshot test, so changing it is a visible, reviewed diff. Endpoints declare the permission they need via
a dependency; they never test `role == "owner"` inline.

| Permission | owner | advocate | junior | viewer |
|---|---|---|---|---|
| org:invite, org:manage_members | yes | - | - | - |
| case:create | yes | yes | - | - |
| case:read | all org cases | member cases | member cases | member cases |
| case:update | all org cases | member cases | member cases | - |
| case:archive, case:manage_members | all org cases | cases where lead | - | - |

Case visibility: owners see every case in their org; others see only cases they are in via
`case_members` (creator becomes `lead`). At least one owner per org must always remain; at least one lead
per case. Both are enforced under a row lock and tested.

## 10. 401 / 403 / 404

- No or invalid session: 401 `unauthenticated`.
- Resource in another org, or a case the user cannot see: 404 `not_found` (never confirm existence).
- Resource visible but action not permitted by role: 403 `forbidden`.
- IDs in paths are always resolved through the tenant-scoped query, never fetched first and checked
  afterwards.

## 11. Security events (table `security_events`, append-only)

login_success, login_failure, logout, session_revoked, password_changed, invitation_created,
invitation_accepted, invitation_revoked, member_role_changed, member_deactivated, rate_limited.
`details` is a small whitelisted JSON object: never passwords, tokens, cookies, or full emails of
unknown accounts.

## 12. Logging

structlog redacts keys containing: password, token, secret, authorization, cookie, csrf. A test logs a
login attempt and asserts none of those values appear in captured output.

## 13. Required tests

- Route inventory: walk `app.routes`; every route not in the explicit PUBLIC allowlist must return 401
  with no session. Adding a route without auth fails the test.
- Cross-tenant: for every case/org endpoint, user of org B gets 404 on org A's resources (GET, PATCH,
  member add, archive) and list endpoints never include them.
- Role matrix test for every permission x role.
- Login: cookie flags; identical failures; rate limit trigger and Retry-After; session id changes at
  login; logout revokes; idle and absolute expiry via fake clock; deactivated user rejected at once;
  password change revokes other sessions.
- CSRF: missing token, wrong token, bad Origin; safe methods unaffected.
- Invitations: single use, expiry, owner role rejected, wrong token.
- Last-owner and last-lead protections.
- Log redaction.
