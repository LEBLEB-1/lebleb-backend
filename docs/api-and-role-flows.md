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
| Moderator | Public reads and moderation queues | None | Read all listings | Review reports; read audit events |
| Platform admin | Public reads and all seller/moderation records | Same moderation operations | Read all listings | Review reports/applications; read audit events |

Roles are Django Groups. Registration assigns only `RegisteredUsers`; approving
a seller application creates the seller profile and adds `ApprovedSellers`.
Platform-admin membership does not set `is_staff` or `is_superuser`. The trusted
Platform Owner superuser may review seller applications without a group; other
role-gated actions still require the appropriate Group.

## Endpoint contract

All collection endpoints use page-number pagination (`page`, `page_size`, up to
100). `GET /api/v1/listings/` supports `category`, `area`, `q`, and
`ordering=created_at|expires_at|price` (prefix `-` for descending order).
Public listing reads always require `status=active` and `expires_at` later than
the current server time, and the seller profile must be approved. Public
coordinates are rounded; owners receive their stored coordinates.

| Method and path | Access | Purpose |
|---|---|---|
| `GET /api/v1/health/` | Public | Process liveness |
| `GET /api/v1/discovery/summary/` | Public | Combine active categories with a filtered and paginated public listing page |
| `POST /api/v1/auth/register/` | Public | Create a registered user; role fields are ignored/not accepted |
| `POST /api/v1/auth/login/` | Public | Obtain JWT access and refresh tokens |
| `POST /api/v1/auth/token/refresh/` | Public refresh-token exchange | Rotate refresh token and return a new access token |
| `POST /api/v1/auth/token/verify/` | Public token check | Validate a JWT |
| `POST /api/v1/auth/logout/` | Bearer access token | Revoke the supplied refresh token |
| `GET /api/v1/auth/me/` | Bearer access token | Return the current user and Group roles |
| `GET /api/v1/categories/`, `GET /api/v1/categories/{id}/` | Public | List or retrieve active categories |
| `GET /api/v1/areas/`, `GET /api/v1/areas/{id}/` | Public | List or retrieve areas |
| `POST /api/v1/areas/` | PlatformAdmin or Platform Owner | Add a root area or child area |
| `GET /api/v1/sellers/`, `GET /api/v1/sellers/{id}/` | Public | List or retrieve approved seller profiles |
| `GET /api/v1/listings/`, `GET /api/v1/listings/{id}/` | Public; owners can also read own listings | Discover or retrieve eligible listings |
| `POST /api/v1/listings/` | Approved seller + `Idempotency-Key` | Publish a listing; seller, status, timestamps, and expiry are server-derived |
| `PATCH /api/v1/listings/{id}/` | Listing owner + approved seller | Edit an active listing |
| `POST /api/v1/listings/{id}/mark-sold/` | Listing owner + approved seller | Mark an active listing sold |
| `POST /api/v1/listings/{id}/withdraw/` | Listing owner + approved seller | Withdraw an active listing |
| `GET /api/v1/seller-applications/`, `GET /api/v1/seller-applications/{id}/` | Applicant or permitted PlatformAdmin | Read own application or review queue |
| `POST /api/v1/seller-applications/` | Registered user + `Idempotency-Key` | Submit a seller application |
| `POST /api/v1/seller-applications/{id}/review/` | PlatformAdmin with action-specific Django permission | Approve or reject an application |
| `GET /api/v1/reports/`, `GET /api/v1/reports/{id}/` | Reporter or moderator/platform admin | Read own reports or moderation queue |
| `POST /api/v1/reports/` | Registered user + `Idempotency-Key` | Report a listing with a controlled reason |
| `POST /api/v1/reports/{id}/review/` | Moderator/platform admin | Dismiss a report or suspend its listing with a reason |
| `GET /api/v1/moderation/audit-events/`, `GET /api/v1/moderation/audit-events/{id}/` | Moderator/platform admin | Read append-only business audit records |

No hard-delete endpoint is exposed. Listing lifecycle changes use explicit
actions and are recorded in status history and audit events. A listing
suspension or terminal state immediately removes it from public reads. Radius
search and spatial indexing remain deferred until GIS/PostGIS is enabled;
current discovery supports area, category, and text filters.

The retryable listing, seller-application, and report create operations require
an `Idempotency-Key` header. Repeating the same key with the same request body
replays the original resource; reusing it for a different body returns `409`.

## JWT-based development check

Start the server with the Windows development settings, then open
`http://127.0.0.1:8000/api/docs/`. To check the core public routes in PowerShell:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/
Invoke-RestMethod http://127.0.0.1:8000/api/v1/categories/
Invoke-RestMethod http://127.0.0.1:8000/api/v1/listings/
```

In Postman, register and log in at `/api/v1/auth/register/` and
`/api/v1/auth/login/`, then set Authorization to **Bearer Token** and paste the
login response's `access` value. No CSRF cookie/header is required for API
requests. Access tokens expire after 15 minutes; refresh tokens last one day
and rotate on use. Save each replacement refresh token. Logout revokes the
refresh token; the current access token expires within 15 minutes.

## Business flow

1. A user registers and receives only the `RegisteredUsers` Group.
2. The user submits one pending seller application and may check its status
   through their own application history.
3. A PlatformAdmin with the matching approve/reject permission reviews it.
   Approval creates the profile, grants `ApprovedSellers`, retains
   `RegisteredUsers`, and records an audit event. Rejection stores an
   applicant-visible reason so the user can correct and resubmit.
4. An approved seller creates a listing. The server derives owner, state, and
   UTC `expires_at`; public queries independently enforce active/unexpired
   visibility.
5. A registered user reports a listing. A moderator may dismiss the report or
   suspend the listing. Both the state history and audit trail record the
   action and reason.

The service implementation is in `apps/auth/accounts/services.py`,
`apps/auth/sellers/services.py`, `apps/listings/services.py`, and
`apps/moderation/services.py`.
