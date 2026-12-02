# Lebleb API and role flows

The backend exposes a versioned JSON API at `/api/v1/`. Django REST Framework
viewsets handle HTTP concerns; service functions own registration, seller
approval, listing lifecycle, reporting, and moderation transactions.

## Role access

| Actor | Public reads | Account and seller actions | Listing actions | Moderation |
|---|---|---|---|---|
| Guest | Active, unexpired listings; categories; areas; approved seller profiles | None | None | None |
| Registered user | Public reads and own reports/applications | Register, apply to sell, report listings | None | None |
| Approved seller | Public reads and own seller data | Apply/report as a registered user | Create, edit, mark sold, withdraw own listings | None |
| Moderator | Public reads and moderation queues | Review seller applications | Read all listings | Review reports; read audit events |
| Platform admin | Public reads and all seller/moderation records | Same moderation operations | Read all listings | Review reports/applications; read audit events |

Roles are Django Groups. Registration assigns only `RegisteredUsers`; approving
a seller application creates the seller profile and adds `ApprovedSellers`.
Platform-admin membership does not set `is_staff` or `is_superuser`, and even a
Django superuser must be in the relevant Group for these API permissions.

## Endpoint contract

All collection endpoints use page-number pagination (`page`, `page_size`, up to
100). `GET /api/v1/listings/` supports `category`, `area`, `q`, and
`ordering=created_at|expires_at|price` (prefix `-` for descending order).
Public listing reads always require `status=active` and `expires_at` later than
the current server time. Public coordinates are rounded; owners receive their
stored coordinates.

| Method and path | Access | Purpose |
|---|---|---|
| `GET /api/v1/health/` | Public | Process liveness |
| `GET /api/v1/auth/csrf/` | Public | Obtain a CSRF token |
| `POST /api/v1/auth/register/` | Public + CSRF | Create a registered user; role fields are ignored/not accepted |
| `POST /api/v1/auth/login/` | Public + CSRF | Start a username/password session |
| `POST /api/v1/auth/logout/` | Authenticated + CSRF | End the session |
| `GET /api/v1/auth/me/` | Authenticated | Return the current user and Group roles |
| `GET /api/v1/categories/`, `GET /api/v1/categories/{id}/` | Public | List or retrieve active categories |
| `GET /api/v1/areas/`, `GET /api/v1/areas/{id}/` | Public | List or retrieve areas |
| `GET /api/v1/sellers/`, `GET /api/v1/sellers/{id}/` | Public | List or retrieve approved seller profiles |
| `GET /api/v1/listings/`, `GET /api/v1/listings/{id}/` | Public; owners can also read own listings | Discover or retrieve eligible listings |
| `POST /api/v1/listings/` | Approved seller + CSRF + `Idempotency-Key` | Publish a listing; seller, status, timestamps, and expiry are server-derived |
| `PATCH /api/v1/listings/{id}/` | Listing owner + approved seller + CSRF | Edit an active listing |
| `POST /api/v1/listings/{id}/mark-sold/` | Listing owner + approved seller + CSRF | Mark an active listing sold |
| `POST /api/v1/listings/{id}/withdraw/` | Listing owner + approved seller + CSRF | Withdraw an active listing |
| `GET /api/v1/seller-applications/`, `GET /api/v1/seller-applications/{id}/` | Applicant or moderator/platform admin | Read own application or moderation queue |
| `POST /api/v1/seller-applications/` | Registered user + CSRF + `Idempotency-Key` | Submit a seller application |
| `POST /api/v1/seller-applications/{id}/review/` | Moderator/platform admin + CSRF | Approve or reject an application |
| `GET /api/v1/reports/`, `GET /api/v1/reports/{id}/` | Reporter or moderator/platform admin | Read own reports or moderation queue |
| `POST /api/v1/reports/` | Registered user + CSRF + `Idempotency-Key` | Report a listing with a controlled reason |
| `POST /api/v1/reports/{id}/review/` | Moderator/platform admin + CSRF | Dismiss a report or suspend its listing with a reason |
| `GET /api/v1/moderation/audit-events/`, `GET /api/v1/moderation/audit-events/{id}/` | Moderator/platform admin | Read append-only business audit records |

No hard-delete endpoint is exposed. Listing lifecycle changes use explicit
actions and are recorded in status history and audit events. A listing
suspension or terminal state immediately removes it from public reads. Radius
search and spatial indexing remain deferred until GIS/PostGIS is enabled;
current discovery supports area, category, and text filters.

The retryable listing, seller-application, and report create operations require
an `Idempotency-Key` header. Repeating the same key with the same request body
replays the original resource; reusing it for a different body returns `409`.

## Session-based development check

Start the server with the Windows development settings, then open
`http://127.0.0.1:8000/api/docs/`. To check the core public routes in PowerShell:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/
Invoke-RestMethod http://127.0.0.1:8000/api/v1/categories/
Invoke-RestMethod http://127.0.0.1:8000/api/v1/listings/
```

For browser clients, first call `/api/v1/auth/csrf/`, retain the session cookie,
and send the returned `csrfToken` as the `X-CSRFToken` header on every unsafe
request. Login rotates the CSRF token; fetch a fresh token after login. The API
uses session cookies rather than bearer tokens.

## Business flow

1. A user registers and receives only the `RegisteredUsers` Group.
2. The user submits one pending seller application.
3. A moderator or platform admin approves/rejects it. Approval creates the
   profile, grants `ApprovedSellers`, and records an audit event.
4. An approved seller creates a listing. The server derives owner, state, and
   UTC `expires_at`; public queries independently enforce active/unexpired
   visibility.
5. A registered user reports a listing. A moderator may dismiss the report or
   suspend the listing. Both the state history and audit trail record the
   action and reason.

The service implementation is in `apps/auth/accounts/services.py`,
`apps/auth/sellers/services.py`, `apps/listings/services.py`, and
`apps/moderation/services.py`.
