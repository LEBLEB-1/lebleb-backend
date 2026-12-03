# Lebleb API Endpoint Contract

This document is the Postman-ready contract for the currently implemented
`/api/v1/` API. Protected API routes use JWT Bearer access tokens; browser
clients do not need Django session cookies or CSRF tokens for these endpoints.
The API uses JSON request and response bodies except for `204 No Content`.

## Base URL and Postman setup

Use the development server as the Postman base URL:

```text
http://127.0.0.1:8000
```

In PowerShell, start it from the backend directory:

```powershell
.\venv\Scripts\Activate.ps1
python manage.py migrate --settings=config.settings.development
python manage.py runserver --settings=config.settings.development
```

In Postman, set `Content-Type: application/json` for JSON requests. Do not set
`Cookie`, `X-CSRFToken`, or form-urlencoded content types for these JWT API
calls. Use Postman's **Authorization → Bearer Token** setting with the access
token returned by login. Postman then sends:

```http
Authorization: Bearer <access-token>
```

Public routes need no Authorization header. Login, token refresh, and token
verify are public; all other routes below explicitly state their role/auth
requirements. `Idempotency-Key` is additionally required for listing creation,
seller application submission, and report creation.

## Authentication and token lifecycle

JWT configuration:

| Setting | Value |
|---|---|
| Access token lifetime | 15 minutes |
| Refresh token lifetime | 1 day |
| Refresh rotation | Enabled |
| Reuse of rotated refresh token | Rejected (blacklisted) |
| Signing algorithm | HS256 |

Set a unique, random `JWT_SIGNING_KEY` in production. If it is not configured,
the signing key falls back to Django's `DJANGO_SECRET_KEY` for local
development. Keep both secrets out of source control and rotate deliberately.
JWT logout revokes the submitted refresh token. An already-issued access token
remains usable until it expires (at most 15 minutes); clients should discard it
immediately on logout.

### Register

`POST /api/v1/auth/register/` — public; no CSRF token required.

Request:

```json
{
  "username": "seller_one",
  "password": "Use-A-Strong-Unique-Password-491!",
  "first_name": "Aster",
  "last_name": "Bekele",
  "email": "aster@example.com",
  "phone_number": "+251911111111"
}
```

Required: `username`, `password`. Optional: `first_name`, `last_name`, `email`,
`phone_number`. The user is assigned only the `RegisteredUsers` role. Any
client-supplied role/group fields are ignored and cannot grant privileges.

Success `201 Created`:

```json
{
  "id": "84c74443-979a-4439-8be8-e47baf100c33",
  "username": "seller_one",
  "first_name": "Aster",
  "last_name": "Bekele",
  "email": "aster@example.com",
  "phone_number": "+251911111111",
  "phone_verified_at": null,
  "roles": ["RegisteredUsers"]
}
```

Common failures: `400 Bad Request` for duplicate username/phone or invalid
password, `429 Too Many Requests` for registration throttling.

### Login / obtain token pair

`POST /api/v1/auth/login/` — public; username/password login.

```json
{
  "username": "seller_one",
  "password": "Use-A-Strong-Unique-Password-491!"
}
```

Success `200 OK`:

```json
{
  "refresh": "<refresh-token>",
  "access": "<access-token>",
  "user": {
    "id": "84c74443-979a-4439-8be8-e47baf100c33",
    "username": "seller_one",
    "first_name": "Aster",
    "last_name": "Bekele",
    "email": "aster@example.com",
    "phone_number": "+251911111111",
    "phone_verified_at": null,
    "roles": ["RegisteredUsers"]
  }
}
```

Set the returned `access` token in Postman's Bearer Token authorization. A
wrong username/password or inactive account returns `401 Unauthorized` as
JSON, for example:

```json
{"detail": "No active account found with the given credentials"}
```

Login is throttled. Repeated attempts can return `429 Too Many Requests`.

### Refresh tokens

`POST /api/v1/auth/token/refresh/` — public token exchange; do not send an
expired access token as the Authorization credential.

```json
{"refresh": "<refresh-token>"}
```

Success `200 OK` (refresh rotation returns both tokens):

```json
{
  "access": "<new-access-token>",
  "refresh": "<new-refresh-token>"
}
```

Save and use the new refresh token; the old refresh token is blacklisted. An
invalid, expired, or previously rotated refresh token returns `401
Unauthorized` as JSON.

### Verify a token

`POST /api/v1/auth/token/verify/` — public token validation utility:

```json
{"token": "<access-or-refresh-token>"}
```

Success: `200 OK` with `{}`. Invalid, expired, or revoked token: `401
Unauthorized` JSON.

### Logout

`POST /api/v1/auth/logout/` — requires a valid access token in the Bearer
header and the corresponding refresh token in the JSON body:

```json
{"refresh": "<refresh-token-for-this-user>"}
```

Success: `204 No Content` with an empty body. The refresh token is blacklisted.
Missing/invalid access token returns `401`; missing, expired, revoked, or
another user's refresh token returns `400` with a field error. Discard both
tokens in the client. The access token is not individually revoked and expires
within 15 minutes.

### Current user

`GET /api/v1/auth/me/` — requires Bearer access token.

Success `200 OK`: same user object as the `user` property in the login
response. Missing/invalid/expired access token returns `401`.

## Common conventions

### Authorization

| Role | API capabilities |
|---|---|
| Guest | Public categories, areas, seller profiles, active/unexpired listing reads, discovery summary |
| `RegisteredUsers` | Own applications/reports; create applications/reports |
| `ApprovedSellers` | Create and mutate own active listings |
| `Moderators` | Review applications/reports; view all records and audit events |
| `PlatformAdmins` | Same API moderation rights as moderators; Group membership alone does not grant Django admin-site access |

An authenticated user without the required role receives `403 Forbidden`.
Protected requests with no valid Bearer credential receive `401 Unauthorized`.
Private object lookups are scoped to the requester; another user's
application/report or another seller's listing mutation returns `404` where
the route scopes the object to its owner.

### Pagination and ordering

List routes return:

```json
{
  "count": 0,
  "next": null,
  "previous": null,
  "results": []
}
```

Use `?page=1&page_size=20`; page size defaults to 20 and is capped at 100.
`next` and `previous` are absolute URLs or `null`.

### Error format and status codes

Seller application, listing, and area endpoints return this error envelope.
Validation failures include field-level `details`:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed. See details for field errors.",
    "details": {
      "area": ["Choose an existing area UUID from GET /api/v1/areas/."]
    }
  }
}
```

Authentication and endpoints outside those viewsets use standard DRF JSON
errors. Do not expect a successful HTTP status with a failure message.

| Status | Meaning |
|---|---|
| `400` | Invalid JSON, invalid query/body, missing required idempotency header, or invalid logout refresh token |
| `401` | Missing/invalid/expired Bearer access token or invalid token credentials |
| `403` | Authenticated user lacks the required role |
| `404` | Unknown resource or resource not visible to this requester |
| `405` | HTTP method not supported by this endpoint |
| `409` | Current business state conflicts with the requested operation or an idempotency key was reused with a different body |
| `429` | Rate limit exceeded |

Example listing state conflict:

```json
{
  "error": {
    "code": "conflict",
    "message": "Only active, unexpired listings can be changed.",
    "details": null
  }
}
```

JWT API routes do not require CSRF cookies. If Postman still shows Django's
HTML `403 CSRF verification failed` page, verify that it calls the routes in
this document, sends JSON, and uses the latest server process/code; do not
disable `CsrfViewMiddleware` to work around that message. The previous explicit
CSRF decorators on register/login/logout have been removed. Django admin and
other browser-session forms retain the normal CSRF protection.

## Public discovery endpoints

### Health

`GET /api/v1/health/` — public liveness check.

```json
{"status": "ok"}
```

This confirms the application process responds; it does not verify database
health.

### Discovery summary

`GET /api/v1/discovery/summary/` — public combined categories and listing page.

Optional query parameters:

| Parameter | Meaning |
|---|---|
| `category` | Category UUID |
| `area` | Area UUID |
| `q` | Case-insensitive substring search in listing title/description |
| `ordering` | `created_at`, `expires_at`, or `price`; prefix `-` for descending |
| `page` | Page number |
| `page_size` | Requested result count, maximum 100 |

Success `200 OK`:

```json
{
  "categories": [
    {
      "id": "70adcd63-5774-4322-bbc1-43f88972bc00",
      "parent": null,
      "name": "Produce",
      "slug": "produce",
      "is_active": true
    }
  ],
  "listings": {
    "count": 1,
    "next": null,
    "previous": null,
    "results": [
      {
        "id": "19f0877d-2771-4f85-bbe3-b7ea4557fe26",
        "seller": {
          "id": "dfac8123-c392-4c16-b9f0-56facb092619",
          "display_name": "Fresh Market",
          "seller_type": "business",
          "business_name": "Fresh Market PLC",
          "public_phone": "+251911111111",
          "description": "Locally sourced produce and household essentials.",
          "area": "48dbec26-da72-4b3b-b996-34b66e2d06b7",
          "created_at": "2026-12-03T07:00:00Z"
        },
        "category": {
          "id": "70adcd63-5774-4322-bbc1-43f88972bc00",
          "parent": null,
          "name": "Produce",
          "slug": "produce",
          "is_active": true
        },
        "area": {
          "id": "48dbec26-da72-4b3b-b996-34b66e2d06b7",
          "parent": null,
          "name": "Bole",
          "area_type": "district"
        },
        "title": "Fresh tomatoes",
        "description": "Locally grown",
        "price": "120.00",
        "quantity_available": "5.000",
        "quantity_unit": "kg",
        "latitude": "9.03",
        "longitude": "38.74",
        "status": "active",
        "duration_minutes": 60,
        "created_at": "2026-12-03T07:00:00Z",
        "expires_at": "2026-12-03T08:00:00Z",
        "sold_at": null
      }
    ]
  }
}
```

The listing result includes only rows where `status=active` and
`expires_at > server_now`. Public coordinates are rounded; listing owners see
their stored precision on owner-accessible representations. Invalid UUID
filters or ordering return `400`.

### Categories

- `GET /api/v1/categories/` — paginated active categories.
- `GET /api/v1/categories/{id}/` — one active category.

Category response fields: `id`, `parent` (UUID or null), `name`, `slug`,
`is_active`. Both routes are public and read-only.

### Areas

- `GET /api/v1/areas/` — paginated area catalog.
- `GET /api/v1/areas/{id}/` — one area.
- `POST /api/v1/areas/` — PlatformAdmin or Platform Owner adds an area.

Area response fields: `id`, `parent` (UUID or null), `name`, `area_type`. Both
GET routes are public. To build a hierarchy, create a root area with
`parent: null`, then create child areas with the root/parent UUID. For example:

```json
{
  "name": "Bole",
  "area_type": "district",
  "parent": "48dbec26-da72-4b3b-b996-34b66e2d06b7"
}
```

`name` and `area_type` are required; `parent` is optional and may be `null`.
Duplicate names under the same parent return a field validation error. Use
`GET /api/v1/areas/?parent=<uuid>&area_type=district` to browse a level, or
`?parent=null` for root areas. Area records can be added through this API but
not edited or deleted; use Django admin for corrections.

### Approved seller profiles

- `GET /api/v1/sellers/` — paginated approved seller profiles.
- `GET /api/v1/sellers/{id}/` — one approved seller profile.

Response fields: `id`, `display_name`, `seller_type`, `business_name`,
`public_phone`, `description`, `area`, `created_at`. Both routes are public and
read-only, and only approved profiles are returned. Seller-profile writes are
not exposed through this API.

### Listings

- `GET /api/v1/listings/` — public eligible listings; an owner may also see
  their own records.
- `GET /api/v1/listings/{id}/` — public eligible listing or the owner's own
  listing.
- `POST /api/v1/listings/` — approved seller creates a listing.
- `PATCH /api/v1/listings/{id}/` — owner edits their active, unexpired listing.
- `POST /api/v1/listings/{id}/mark-sold/` — owner marks active listing sold.
- `POST /api/v1/listings/{id}/withdraw/` — owner withdraws active listing.

List query parameters: `category=<uuid>`, `area=<uuid>`, `q=<text>`,
`ordering=created_at|expires_at|price` (optional leading `-`), `page`, and
`page_size`.

Create requires `Authorization: Bearer <access-token>` and
`Idempotency-Key: <unique-client-key>`. Required JSON fields are `title`,
`price`, `quantity_available`, `quantity_unit`, `latitude`, `longitude`,
`duration_minutes`, `category` (an existing active category UUID), and `area`
(an existing area UUID). `description` and `location_details` are optional.
The seller is derived from the token; never send a seller/user ID.

```json
{
  "title": "Fresh tomatoes",
  "description": "Locally grown",
  "price": "120.00",
  "quantity_available": "5.000",
  "quantity_unit": "kg",
  "latitude": "9.030000",
  "longitude": "38.740000",
  "location_details": "Near Bole Medhanialem",
  "duration_minutes": 60,
  "category": "70adcd63-5774-4322-bbc1-43f88972bc00",
  "area": "48dbec26-da72-4b3b-b996-34b66e2d06b7"
}
```

Allowed `duration_minutes`: `60`, `300`, `1440`, `10080`. The server sets
seller, active status, creation time, and expiry time. Success: `201 Created`
with a Listing response as in the discovery example. Repeating the same key
and body returns the original listing with `201`; reusing the key with a
different body returns `409`.

For now, use the existing hierarchical area catalog plus the optional
`location_details` landmark (for example, a market or well-known building).
No GIS/PostGIS installation is required. Latitude and longitude are required
decimal coordinates; provide a public-safe approximate point, not a private
residential pin. Public responses round coordinates; the owner sees full
precision. An invalid/nonexistent area returns `400` with a clear `area`
field error; missing fields and invalid coordinate ranges return `400` with
field-specific details.

PATCH accepts any subset of the create fields except `duration_minutes`;
status, seller, created time, expiry, and sold time cannot be changed through
the request. Success: `200 OK` with Listing response.

Mark-sold and withdraw need no body. Success: `200 OK` with updated Listing
response. Invalid state returns `409`; non-owner or invisible resource returns
`404`.

### Seller applications

- `GET /api/v1/seller-applications/` — applicant sees own applications;
  PlatformAdmins with `view_seller_applications` permission see the queue.
- `GET /api/v1/seller-applications/{id}/` — same access scope.
- `POST /api/v1/seller-applications/` — registered user submits an application.
- `POST /api/v1/seller-applications/{id}/review/` — a PlatformAdmin with the
  matching `approve_seller` or `reject_seller` permission reviews it. A user
  cannot review their own application.

Submission requires a Bearer access token, `Idempotency-Key`, and:

```json
{
  "proposed_display_name": "Fresh Market",
  "seller_type": "business",
  "business_name": "Fresh Market PLC",
  "contact_phone": "+251911111111",
  "description": "Locally sourced produce and household essentials.",
  "area": "48dbec26-da72-4b3b-b996-34b66e2d06b7"
}
```

`seller_type` is `individual` or `business`; `business_name` and `area` are
optional. The authenticated user is recorded as the applicant; client-supplied
user, status, reviewer, and timestamps are ignored. Success is `201 Created`
with `status: "pending"`. Submission does not grant seller permissions.
Identical idempotency retries return the original application; reusing the key
with another body returns `409`. A second pending application returns `409`
with `error.code: "pending_application_exists"`.

Example `201 Created` response:

```json
{
  "id": "84c74443-979a-4439-8be8-e47baf100c33",
  "proposed_display_name": "Fresh Market",
  "seller_type": "business",
  "business_name": "Fresh Market PLC",
  "contact_phone": "+251911111111",
  "description": "Locally sourced produce and household essentials.",
  "area": "48dbec26-da72-4b3b-b996-34b66e2d06b7",
  "status": "pending",
  "created_at": "2026-12-03T07:00:00Z",
  "updated_at": "2026-12-03T07:00:00Z",
  "reviewed_by": null,
  "reviewed_at": null,
  "rejection_reason": ""
}
```

Review request:

```json
{
  "decision": "reject",
  "review_notes": "Internal verification notes.",
  "rejection_reason": "Please provide a clearer business description."
}
```

`decision` is `approve` or `reject`. `review_notes` is optional and internal;
it is never included in the applicant-facing response. Rejection requires a
nonempty `rejection_reason`, returned to the applicant so they can correct and
resubmit. On approval, the service atomically creates an approved SellerProfile,
records reviewer/time, and adds `ApprovedSellers` while retaining
`RegisteredUsers`. On rejection, the account and its RegisteredUsers role
remain unchanged and no seller profile or seller role is created.

Success is `200 OK`. Applicants can use the collection/detail GET endpoints to
check current and prior application status. A rejected applicant may submit a
new application. Repeated review of a non-pending application returns `409`.

Seller-application errors use a consistent JSON envelope:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed. See details for field errors.",
    "details": {
      "rejection_reason": ["A clear rejection reason is required so the applicant can correct and resubmit."]
    }
  }
}
```

Common codes are `validation_error` (400), `authentication_required` (401),
`permission_denied` (403), `seller_application_not_found` (404), and a
specific conflict code such as `pending_application_exists` or
`application_already_reviewed` (409).

### Reports and moderation

- `GET /api/v1/reports/` — reporter sees own reports; moderators/platform
  admins see all.
- `GET /api/v1/reports/{id}/` — same access scope.
- `POST /api/v1/reports/` — registered user reports a listing.
- `POST /api/v1/reports/{id}/review/` — moderator/platform admin reviews.
- `GET /api/v1/moderation/audit-events/` — moderator/platform admin only.
- `GET /api/v1/moderation/audit-events/{id}/` — moderator/platform admin only.

Create report requires `Idempotency-Key`:

```json
{
  "listing": "19f0877d-2771-4f85-bbe3-b7ea4557fe26",
  "reason": "unsafe",
  "description": "The listing appears unsafe."
}
```

Allowed reasons: `unsafe`, `spam`, `misleading`, `other`. `description` is
optional and may be empty. Success: `201 Created` with the report's `id`,
`listing`, `reporter`, `reason`, `description`, `status`, `created_at`, and
`reviewed_at`. Only one pending report per user/listing is allowed; duplicate
pending reports return `409`. Reporter responses never include moderator-only
review notes.

Review request:

```json
{"decision": "suspend", "review_note": "Safety concern confirmed"}
```

`decision` must be `suspend` or `dismiss`; `review_note` must be nonempty and no
more than 2000 characters. Success: `200 OK` with moderation report fields
including `reviewed_by` and `review_note`. A suspend decision changes an
active listing to suspended, records status history, and creates audit events.
Only pending reports can be reviewed; invalid state returns `409`.

Audit response fields: `id`, `actor` (UUID or null), `action`, `target_type`,
`target_id`, `reason`, `occurred_at`. Audit routes are read-only.

## Endpoint inventory

| Method | Path | Access |
|---|---|---|
| GET | `/api/v1/health/` | Public |
| POST | `/api/v1/auth/register/` | Public |
| POST | `/api/v1/auth/login/` | Public |
| POST | `/api/v1/auth/token/refresh/` | Public |
| POST | `/api/v1/auth/token/verify/` | Public |
| POST | `/api/v1/auth/logout/` | Bearer access token |
| GET | `/api/v1/auth/me/` | Bearer access token |
| GET | `/api/v1/discovery/summary/` | Public |
| GET | `/api/v1/categories/`, `/api/v1/categories/{id}/` | Public |
| GET, POST | `/api/v1/areas/` | Public GET; PlatformAdmin/Owner POST |
| GET | `/api/v1/areas/{id}/` | Public |
| GET | `/api/v1/sellers/`, `/api/v1/sellers/{id}/` | Public |
| GET, POST | `/api/v1/listings/` | Public GET; approved-seller POST |
| GET, PATCH | `/api/v1/listings/{id}/` | Public/owner GET; owner PATCH |
| POST | `/api/v1/listings/{id}/mark-sold/` | Listing owner, approved seller |
| POST | `/api/v1/listings/{id}/withdraw/` | Listing owner, approved seller |
| GET, POST | `/api/v1/seller-applications/` | Own history; registered-user POST |
| GET | `/api/v1/seller-applications/{id}/` | Applicant or authorized PlatformAdmin |
| POST | `/api/v1/seller-applications/{id}/review/` | PlatformAdmin with action-specific permission |
| GET, POST | `/api/v1/reports/` | Scoped GET; registered-user POST |
| GET | `/api/v1/reports/{id}/` | Reporter or moderator/admin |
| POST | `/api/v1/reports/{id}/review/` | Moderator/platform admin |
| GET | `/api/v1/moderation/audit-events/`, `/api/v1/moderation/audit-events/{id}/` | Moderator/platform admin |
| GET | `/api/schema/`, `/api/docs/`, `/api/redoc/` | OpenAPI, Swagger UI, ReDoc |

No hard-delete endpoint or generic HTTP method-tunneling endpoint is exposed.
Listing coordinates are approximate for public users. GIS/PostGIS radius search,
media uploads, OTP/phone verification, and password recovery are not implemented.
The larger pasted Stage 3 design is not all implemented yet: `/listings/my/`,
listing renewal, automated risk moderation, moderator listing queues/actions,
report assignment/resolution, and batch-operation endpoints are not available.
Use the existing `/api/v1/listings/`, `/api/v1/reports/`, and
`/api/v1/moderation/audit-events/` routes documented above until those stages
are implemented.

## Postman request sequence

1. `POST {{baseUrl}}/api/v1/auth/register/` with JSON registration body.
2. `POST {{baseUrl}}/api/v1/auth/login/` with username/password.
3. Copy the response `access` value into Postman Authorization → Bearer Token.
4. Call `GET {{baseUrl}}/api/v1/auth/me/` to verify authentication.
5. To create a listing/application/report, add a unique `Idempotency-Key`
   header and use the required role.
6. When the access token expires, call
   `POST {{baseUrl}}/api/v1/auth/token/refresh/` with the current refresh token.
   Store both returned tokens because refresh rotation invalidates the old one.
7. To log out, call `POST {{baseUrl}}/api/v1/auth/logout/` with the access
   Bearer token and current refresh token body.

Suggested Postman environment variable:

```text
baseUrl = http://127.0.0.1:8000
accessToken = <copy from login or refresh>
refreshToken = <copy from login or refresh>
```

## Scaling and batching decision

The purpose-built discovery summary saves a client round trip when a screen
needs categories and listings, but does not reduce SQL work: it reads a
paginated listing count/page and active categories. Listing relations use
`select_related`, and the page is bounded to 100. No high-concurrency
benchmark has been run, so no throughput/latency gain is claimed.

Do not use a generic endpoint that instantiates ViewSets or executes arbitrary
GET/POST/PUT/DELETE operations in parallel threads. Such tunneling duplicates
database work, complicates per-operation authorization and transaction
semantics, and can raise connection/lock pressure. Use the existing explicit
service-backed mutation routes. Before claiming scale readiness, load-test a
representative data volume and request mix and record database query counts,
throughput, errors, database saturation, and p50/p95/p99 latency.
