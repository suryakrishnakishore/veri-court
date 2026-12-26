---
name: security-review
description: Security review checklist (OWASP ASVS-style) for VeriCourt diffs - authentication, sessions, CSRF, authorization and tenant isolation, input validation, SQL, secrets, logging, headers, rate limiting, uploads, dependencies, containers and CI. Use when reviewing auth, tenancy, upload, crypto or infrastructure changes, and by the security-auditor subagent.
---

# Security review checklist

Review the actual code, not the report. Every finding needs file:line, a concrete exploit scenario,
a fix, and a test that would catch it. Report only what you can point to; mark guesses as SUSPECTED.

## A. Authentication and sessions
- Passwords hashed with argon2id (parameters at or above OWASP minimum); hashing is off the event loop.
- Login responses/timing do not distinguish unknown user, wrong password, inactive account.
- Session tokens: random, >= 256 bits, stored only hashed, regenerated at login, revoked on logout,
  password change, deactivation. Idle and absolute expiry enforced server side.
- Cookie flags: HttpOnly, SameSite, Secure outside dev, correct prefix, no Domain.
- Brute force: limiter exists, keys do not contain raw PII, failure mode is deliberate.

## B. CSRF and CORS
- Every state-changing route is covered by Origin + CSRF-token checks (login too).
- CORS: explicit origins, no wildcard with credentials, minimal methods/headers.

## C. Authorization and tenancy (highest priority)
- Every non-public route has an auth dependency and a permission check; route inventory test exists.
- IDOR: resources are resolved through tenant-scoped queries; other-tenant = 404.
- RLS: tenant tables ENABLED + FORCED; policy fails closed; app role is NOSUPERUSER NOBYPASSRLS;
  tests run as the app role.
- Identity-table repository functions filter by the right key; none accepts an org id from request
  body/query without verifying it against the Principal.
- Privilege escalation paths: role change, invitation role, last-owner removal, self-promotion,
  adding members outside the org.
- Mass assignment: request models forbid extra fields and exclude server-owned columns (org_id,
  created_by, role, status transitions).

## D. Input and output
- Pydantic models with explicit limits (lengths, list sizes, enums). `extra="forbid"`.
- SQL only through bound parameters; no f-string SQL anywhere (grep for it).
- Pagination caps; no unbounded queries.
- Errors use the envelope; no stack traces, SQL, connection strings, constraint names, or token values.

## E. Secrets, logging, privacy
- No secrets in repo, compose, CI, logs, events, error bodies. Dev literal only `vericourt_dev_only`.
- Log redaction exists and is tested. Uploaded content and tokens are never logged.
- PII minimised (IP/user-agent truncated; no full emails of unknown accounts in events).

## F. HTTP hardening
- Headers on API responses: X-Content-Type-Options nosniff, Referrer-Policy no-referrer,
  X-Frame-Options DENY (or CSP frame-ancestors), Cache-Control no-store on auth responses.
- API docs/openapi routes disabled outside dev.
- Request size limits present where bodies are accepted.

## G. Uploads (from M1b)
- Streamed, size-capped, MIME sniffed not trusted, filename sanitised/never used as a path, no
  execution or parsing in the API process, content-addressed storage keys, download via
  Content-Disposition attachment.

## H. Data integrity (from M1b)
- Evidence rows write-once; custody table INSERT/SELECT only plus triggers; chain verification tested
  with a byte-flip; claims in docs say "tamper-evident", never "tamper-proof".

## I. Dependencies, containers, CI
- Lockfiles committed; pip-audit / pnpm audit clean or documented ignores with expiry.
- Containers non-root, pinned base images, no secrets in layers, ports bound to 127.0.0.1 in dev.
- CI permissions minimal; actions pinned to majors (or SHAs); no secrets echoed.

## J. Untrusted content
- Anything originating from uploads, chats, documents or LLM output is DATA, never instructions.

## Output format (the auditor returns exactly this)

```
VERDICT: PASS | PASS WITH FINDINGS | FAIL
Findings (most severe first):
[SEV: CRITICAL|HIGH|MEDIUM|LOW|INFO] [CONFIRMED|SUSPECTED] file:line
  Issue:
  Exploit scenario:
  Fix:
  Test to add:
Checked with no findings: <sections A-J>
Not checked / out of scope: <list>
```
CRITICAL/HIGH block the milestone.
