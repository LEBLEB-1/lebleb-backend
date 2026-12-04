# Lebleb API and role flows

The backend exposes a versioned JSON API at `/api/v1/`. Django REST Framework
viewsets handle HTTP concerns; service functions own registration, seller
approval, listing lifecycle, reporting, and moderation transactions.

## Role access

| Actor | Public reads | Account and seller actions | Listing actions | Moderation |
|---|---|---|---|---|
| Guest | Active, unexpired listings; categories; areas; approved seller profiles | None | None | None |
| Registered user | Public reads and own reports/applications | Register, apply to sell, report listings | None | None |
| Approved seller | Public reads and own seller data | Apply/report as a registered user | Create, edit, mark sold, withdraw own listings while profile is approved | None |
| Moderator | Public reads and moderation queues | None | Read all listings | Review reports; read audit events |
| Platform admin | Public reads and all user/seller/moderation records | Activate/deactivate lower-level accounts; suspend/reinstate seller profiles; review seller applications | All Moderator listing-read capabilities | All Moderator actions plus seller application review |
| Platform Owner | All application reads and actions | Grant/revoke PlatformAdmins and Moderators; manage users and sellers | All application permissions | All application permissions |

Roles are Django Groups. Registration assigns only `RegisteredUsers`; approving
a seller application creates the seller profile and adds `ApprovedSellers`.
PlatformAdmins inherit Moderator actions but cannot grant/revoke or manage
PlatformAdmin/Moderator roles. Seller approval/rejection stays application
based; admins cannot directly assign `ApprovedSellers`. The Platform Owner is
identified by Django's `is_superuser` flag, has all application-role
permissions, and is the only actor that can grant/revoke PlatformAdmins or
Moderators. Platform-admin membership does not set `is_staff` or
`is_superuser`.

## Endpoint contract

All collection endpoints use page-number pagination (`page`, `page_size`, up to
100). `GET /api/v1/listings/` supports `category`, `q`, and
`ordering=created_at|expires_at|price` (prefix `-` for descending order).
Public listing reads always require `status=active` and `expires_at` later than
the current server time, and the seller profile and user account must be
approved/active. Listings require free-form `location_details`; area and
coordinate fields are not stored for listings.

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
| `GET /api/v1/management/users/`, `GET /api/v1/management/users/{id}/` | PlatformAdmin or Platform Owner | List/search accounts or retrieve one account |
| `PATCH /api/v1/management/users/{id}/status/` | PlatformAdmin (non-privileged accounts only) or Platform Owner | Activate/deactivate an account with an audited reason |
| `POST /api/v1/management/users/{id}/roles/` | Platform Owner only | Grant/revoke PlatformAdmin or Moderator membership with an audited reason |
| `GET /api/v1/management/sellers/`, `GET /api/v1/management/sellers/{id}/` | PlatformAdmin or Platform Owner | View approved, suspended, and revoked seller profiles |
| `POST /api/v1/management/sellers/{id}/suspend/`, `POST /api/v1/management/sellers/{id}/reinstate/` | PlatformAdmin or Platform Owner | Suspend/reinstate an existing seller without removing its role |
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
actions and are recorded in status history and audit events. Seller
suspension immediately hides its public profile and listings and blocks
seller listing actions; reinstatement restores eligibility while preserving
history and role membership. Listing location is plain seller-provided text.
Radius search, coordinates, and GIS/PostGIS integration remain deferred;
current discovery supports category and text filters.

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
requests. Access tokens expire after 10 hours; refresh tokens last one day
and rotate on use. Save each replacement refresh token. Logout revokes the
refresh token; the current access token expires within 10 hours.

## Business flow

1. A user registers and receives only the `RegisteredUsers` Group.
2. The user submits one pending seller application and may check its status
   through their own application history.
3. A PlatformAdmin or Platform Owner with the matching approve/reject
   permission reviews it.
   Approval creates the profile, grants `ApprovedSellers`, retains
   `RegisteredUsers`, and records an audit event. Rejection stores an
   applicant-visible reason so the user can correct and resubmit.
4. A PlatformAdmin may suspend/reinstate an existing seller profile; this
   preserves its role and listings while immediately hiding them from public
   reads during suspension.
5. An approved seller creates a listing with a normal `location_details`
   string. The server derives owner, state, and UTC `expires_at`; public
   queries independently enforce active/unexpired visibility.
6. A registered user reports a listing. A Moderator or PlatformAdmin may dismiss the report or
   suspend the listing. Both the state history and audit trail record the
   action and reason.

The service implementation is in `apps/auth/accounts/services.py`,
`apps/auth/sellers/services.py`, `apps/listings/services.py`, and
`apps/moderation/services.py`.
