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
| Access token lifetime | 10 hours |
| Refresh token lifetime | 1 day |
| Refresh rotation | Enabled |
| Reuse of rotated refresh token | Rejected (blacklisted) |
| Signing algorithm | HS256 |

Set a unique, random `JWT_SIGNING_KEY` in production. If it is not configured,
the signing key falls back to Django's `DJANGO_SECRET_KEY` for local
development. Keep both secrets out of source control and rotate deliberately.
JWT logout revokes the submitted refresh token. An already-issued access token
remains usable until it expires (at most 10 hours); clients should discard it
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
within 10 hours.

### Current user

`GET /api/v1/auth/me/` — requires Bearer access token.

Success `200 OK`: same user object as the `user` property in the login
response. Missing/invalid/expired access token returns `401`.

## Common conventions

### Authorization

| Role | API capabilities |
|---|---|
| Guest | Public categories, areas, approved seller profiles, active/unexpired listings, discovery summary |
| `RegisteredUsers` | Own applications/reports; create applications/reports |
| `ApprovedSellers` | Create and mutate own active listings while the seller profile is approved |
| `Moderators` | Review reports; view all reports and audit events |
| `PlatformAdmins` | All Moderator actions, seller application review, user activation/deactivation, seller suspension/reinstatement, and adding areas |
| Platform Owner | Django superuser; has all application-role permissions and is the only actor that can grant/revoke `PlatformAdmins` or `Moderators` |

PlatformAdmins cannot grant, revoke, or manage another PlatformAdmin or
Moderator role. Seller approval/rejection remains application-based; admins
cannot directly assign the `ApprovedSellers` role. Disabling a user or
suspending a seller preserves their history; re-enabling/reinstating restores
eligibility when the underlying seller profile is approved. Platform Owner is
identified by Django's `is_superuser` flag, not a client-editable group.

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

Seller application, listing, area, and management endpoints return this error
envelope. Validation failures include field-level `details`:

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
        "title": "Fresh tomatoes",
        "description": "Locally grown",
        "price": "120.00",
        "quantity_available": "5.000",
        "quantity_unit": "kg",
        "location_details": "Near Bole Medhanialem",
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

The listing result includes only rows where `status=active`,
`expires_at > server_now`, the seller profile is approved, and the seller's
account is active. Listings use free-form `location_details`; coordinate and
area fields are not part of the listing contract. Invalid UUID filters or
ordering return `400`.

### Categories

#### `GET /api/v1/categories/`

Public, read-only, paginated list of active categories. Optional query
parameters: `page` and `page_size` (maximum 100).

Success `200 OK`:

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "70adcd63-5774-4322-bbc1-43f88972bc00",
      "parent": null,
      "name": "Produce",
      "slug": "produce",
      "is_active": true
    }
  ]
}
```

#### `GET /api/v1/categories/{id}/`

Public, read-only lookup of one active category. Replace `{id}` with the
category UUID. Success is `200 OK` with the same category fields shown above;
an unknown or inactive category returns `404 Not Found`.

### Areas

#### `GET /api/v1/areas/`

Public, paginated area catalog. Optional query parameters:

| Parameter | Meaning |
|---|---|
| `parent` | Parent area UUID; use `null` for root areas |
| `area_type` | Case-insensitive area type filter |
| `q` | Case-insensitive substring search in area names |
| `page`, `page_size` | Pagination; page size is capped at 100 |

Success is `200 OK` with the standard paginated envelope and area objects
containing `id`, `parent` (UUID or `null`), `name`, and `area_type`.

#### `GET /api/v1/areas/{id}/`

Public, read-only lookup of one area by UUID. Success is `200 OK` with the
area fields above; an unknown area returns `404 Not Found`.

#### `POST /api/v1/areas/`

Adds an area. Requires an authenticated PlatformAdmin or Platform Owner
(superuser); no idempotency header is required. Request JSON:

```json
{
  "name": "Bole",
  "area_type": "district",
  "parent": null
}
```

`name` and `area_type` are required; `parent` is optional and may be `null`
or an existing parent-area UUID. Success is `201 Created` with the created
area object (`id`, `parent`, `name`, `area_type`). A duplicate name under the
same parent or an invalid parent UUID returns `400 Bad Request`; missing or
invalid authentication returns `401`, and insufficient role returns `403`.
Create a root area with `parent: null`, then use its UUID as the `parent` for
child areas. Areas can be added through this API but not edited or deleted;
use Django admin for corrections.

### Approved seller profiles

#### `GET /api/v1/sellers/`

Public, read-only, paginated list of approved seller profiles. Optional query
parameters: `page` and `page_size` (maximum 100).

#### `GET /api/v1/sellers/{id}/`

Public, read-only lookup of one approved seller profile by UUID. Both seller
GET routes return `200 OK`; the list uses the standard paginated envelope.
Each seller object contains `id`, `display_name`, `seller_type`
(`individual` or `business`), `business_name`, `public_phone`, `description`,
`area` (UUID or `null`), and `created_at`. Unapproved or unknown profiles
return `404 Not Found` on detail lookup. Seller-profile writes are not exposed
through this API.

### Listings

#### `GET /api/v1/listings/`

Public, paginated listing search. Returns active, unexpired listings from
approved sellers; an authenticated user also sees their own listings, and
Moderators/PlatformAdmins can see all listings.

List query parameters: `category=<uuid>`, `q=<text>`,
`ordering=created_at|expires_at|price` (optional leading `-`), `page`, and
`page_size`. The response is `200 OK` with the standard paginated envelope;
each result uses the Listing response shape shown in the discovery example.
Invalid UUID filters or ordering return `400 Bad Request`.

#### `GET /api/v1/listings/{id}/`

Public, read-only lookup of an eligible listing, or of the authenticated
requester's own listing. Moderators/PlatformAdmins may view any listing.
Success is `200 OK` with one Listing response. Unknown or invisible listings
return `404 Not Found`.

#### `POST /api/v1/listings/`

Creates a listing for the authenticated approved seller. Requires the
Bearer access token, `Idempotency-Key`, and JSON fields listed below.

Use `Authorization: Bearer <access-token>` and
`Idempotency-Key: <unique-client-key>`. Required JSON fields are `title`,
`price`, `quantity_available`, `quantity_unit`, `location_details`,
`duration_minutes`, and `category` (an existing active category UUID).
`description` is optional. `location_details` is required, nonempty text up to
250 characters (for example, a market or nearby landmark). The seller is
derived from the token; never send a seller/user ID.

```json
{
  "title": "Fresh tomatoes",
  "description": "Locally grown",
  "price": "120.00",
  "quantity_available": "5.000",
  "quantity_unit": "kg",
  "location_details": "Near Bole Medhanialem",
  "duration_minutes": 60,
  "category": "70adcd63-5774-4322-bbc1-43f88972bc00"
}
```

Allowed `duration_minutes`: `60`, `300`, `1440`, `10080`. The server sets
seller, active status, creation time, and expiry time. Success: `201 Created`
with a Listing response as in the discovery example. Repeating the same key
and body returns the original listing with `201`; reusing the key with a
different body returns `409 Conflict`. Missing idempotency key or invalid
fields return `400`; missing/invalid authentication returns `401`, and a user
without the approved-seller role receives `403`.

Listing location is currently the seller-provided `location_details` text.
The hierarchical area catalog remains available for seller applications and
seller profiles, but listings no longer require or store an area or
coordinates. Coordinate/GIS integrations are deferred. Missing or blank
`location_details` and attempts to submit the removed `area`, `latitude`, or
`longitude` fields return `400` with field-specific details.

#### `PATCH /api/v1/listings/{id}/`

Updates an owned active, unexpired listing. Requires an approved-seller
Bearer token. PATCH accepts any subset of the create fields except
`duration_minutes`; status, seller, created time, expiry, and sold time cannot
be changed through the request. Success is `200 OK` with the updated Listing
response. An invisible/non-owned listing returns `404`; an invalid listing
state returns `409`; invalid fields return `400`.

#### `POST /api/v1/listings/{id}/mark-sold/` and
`POST /api/v1/listings/{id}/withdraw/`

These owner-only state changes require an approved-seller Bearer token and an
empty request body. `mark-sold` marks an active listing as sold and records
`sold_at`; `withdraw` withdraws an active listing. Each returns `200 OK` with
the updated Listing response. Invalid state returns `409`; non-owner or
invisible resource returns `404`.

### Platform management

These endpoints require a Bearer access token. PlatformAdmins and the
Platform Owner can manage lower-level user and seller accounts. Only the
Platform Owner can grant or revoke the `PlatformAdmins` and `Moderators`
groups. All successful changes are recorded as moderation audit events.

The user-management response contains `id`, `username`, `first_name`,
`last_name`, `email`, `phone_number`, `is_active`, `is_platform_owner`,
`roles`, and `created_at`.

#### `GET /api/v1/management/users/`

PlatformAdmin or Platform Owner lists accounts. Standard pagination applies.
Optional query parameters: `q` searches username, first/last name, and email;
`is_active=true|false` filters by account status. Success is `200 OK` with the
standard paginated envelope and user objects.

#### `GET /api/v1/management/users/{id}/`

PlatformAdmin or Platform Owner retrieves one account by UUID. Success is
`200 OK` with the user-management response; an unknown account returns `404`.

#### `PATCH /api/v1/management/users/{id}/status/`

PlatformAdmin or Platform Owner enables/disables an account. PlatformAdmins
may only change non-privileged accounts; they cannot change the status of a
PlatformAdmin, Moderator, or Platform Owner. Request:

```json
{
  "is_active": false,
  "reason": "Repeated policy violations."
}
```

Both fields are required; `reason` must be nonempty and at most 2000
characters. Success is `200 OK` with the updated user object. Disabling an
account blocks authenticated actions and hides that seller's public profile
and listings; data and roles are retained. The change is audited as
`user.deactivated` or `user.activated`.

#### `POST /api/v1/management/users/{id}/roles/`

Platform Owner only. Grants or revokes the `PlatformAdmins` or `Moderators`
group for the target account. PlatformAdmins cannot call this endpoint;
`RegisteredUsers` membership is assigned at registration, and
`ApprovedSellers` membership is granted through seller-application approval,
not directly through this endpoint.

```json
{
  "role": "PlatformAdmins",
  "action": "grant",
  "reason": "Approved by the Platform Owner."
}
```

`role` is `PlatformAdmins` or `Moderators`; `action` is `grant` or `revoke`;
all fields are required and `reason` is limited to 2000 nonempty characters.
Success is `200 OK` with the updated user object. Changes are audited as
`user.role.granted` or `user.role.revoked`.

#### `GET /api/v1/management/sellers/` and
`GET /api/v1/management/sellers/{id}/`

PlatformAdmin or Platform Owner lists or retrieves seller profiles, including
suspended/revoked profiles. The list is paginated. Each seller object contains
`id`, `user` (UUID), `user_is_active`, `display_name`, `seller_type`,
`business_name`, `public_phone`, `description`, `area` (UUID or `null`),
`approval_status`, `created_at`, and `updated_at`.

#### `POST /api/v1/management/sellers/{id}/suspend/` and
`POST /api/v1/management/sellers/{id}/reinstate/`

PlatformAdmin or Platform Owner suspends an approved seller or reinstates a
suspended seller. Request:

```json
{"reason": "Seller verification requires follow-up."}
```

`reason` is required, nonempty, and limited to 2000 characters. Success is
`200 OK` with the updated seller object. Only an approved seller can be
suspended and only a suspended seller can be reinstated; invalid state
returns `409`, and an unknown profile returns `404`. Suspension preserves the
`ApprovedSellers` role and all records, but hides the seller's public profile
and listings and blocks listing creation/changes. Reinstatement restores
eligibility without recreating the role. Both transitions are audited.

### Seller applications

#### `GET /api/v1/seller-applications/`

Requires a Bearer access token. Applicants see their own application history;
an authorized PlatformAdmin (or superuser) with
`sellers.view_seller_applications` permission sees the full queue. Optional
query parameters: `page` and `page_size` (maximum 100). Success is `200 OK`
with the standard paginated envelope and seller-application objects.

#### `GET /api/v1/seller-applications/{id}/`

Requires a Bearer access token and has the same owner/admin scope as the list.
Success is `200 OK` with one seller-application object; an unknown or
invisible application returns `404 Not Found`.

Seller-application response fields are `id`, `proposed_display_name`,
`seller_type`, `business_name`, `contact_phone`, `description`, `area` (UUID
or `null`), `status`, `created_at`, `updated_at`, `reviewed_by` (UUID or
`null`), `reviewed_at` (timestamp or `null`), and `rejection_reason`.
Reviewer-only `review_notes` are never returned.

#### `POST /api/v1/seller-applications/`

Submits a seller application. Requires a Bearer access token for a
`RegisteredUsers` account and an `Idempotency-Key` header. Required fields
are `proposed_display_name`, `seller_type`, and `contact_phone`; optional
fields are `business_name`, `description`, and `area`.

Request:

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

#### `POST /api/v1/seller-applications/{id}/review/`

Reviews a pending application. Requires a PlatformAdmin (or superuser) with
`sellers.review_seller_application` and the matching `sellers.approve_seller`
or `sellers.reject_seller` permission. The applicant cannot review their own
application unless the reviewer is the Platform Owner. Request:

```json
{
  "decision": "reject",
  "review_notes": "Internal verification notes.",
  "rejection_reason": "Please provide a clearer business description."
}
```

`decision` is `approve` or `reject`. `review_notes` and
`rejection_reason` are optional strings of at most 2000 characters;
`review_notes` is internal and never returned. Rejection requires a nonempty
`rejection_reason`, returned to the applicant so they can correct and
resubmit. On approval, the service atomically creates an approved
SellerProfile, records reviewer/time, and adds `ApprovedSellers` while
retaining `RegisteredUsers`. On rejection, the account and its
`RegisteredUsers` role remain unchanged and no seller profile or seller role
is created.

Success is `200 OK` with the updated seller-application response described
above. Applicants can use the collection/detail GET endpoints to check current
and prior application status. A rejected applicant may submit a new
application. Repeated review of a non-pending application returns `409`.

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

#### `GET /api/v1/reports/`

Requires a Bearer access token. A reporter sees their own reports; Moderators
and PlatformAdmins see all reports. Optional query parameters: `page` and
`page_size` (maximum 100). Success is `200 OK` with the standard paginated
envelope and report objects.

#### `GET /api/v1/reports/{id}/`

Requires a Bearer access token and has the same reporter/moderator scope.
Success is `200 OK` with one report object; unknown or invisible reports
return `404 Not Found`.

Reporter-facing report fields are `id`, `listing` (UUID), `reporter` (UUID),
`reason`, `description`, `status`, `created_at`, and `reviewed_at`.
Moderators and PlatformAdmins also receive `reviewed_by` (UUID or `null`) and
`review_note`. Possible statuses are `pending`, `action_taken`, and
`dismissed`.

Example reporter-facing report response:

```json
{
  "id": "d4635e2a-a8ce-4769-b62e-d84aebce9d3e",
  "listing": "19f0877d-2771-4f85-bbe3-b7ea4557fe26",
  "reporter": "84c74443-979a-4439-8be8-e47baf100c33",
  "reason": "unsafe",
  "description": "The listing appears unsafe.",
  "status": "pending",
  "created_at": "2026-12-03T07:00:00Z",
  "reviewed_at": null
}
```

#### `POST /api/v1/reports/`

Creates a report for a listing. Requires a Bearer access token for a
`RegisteredUsers` account and an `Idempotency-Key` header. Request:

```json
{
  "listing": "19f0877d-2771-4f85-bbe3-b7ea4557fe26",
  "reason": "unsafe",
  "description": "The listing appears unsafe."
}
```

`listing` must be an existing listing UUID; `reason` is required and must be
`unsafe`, `spam`, `misleading`, or `other`. `description` is optional and may
be empty. Success is `201 Created` with the reporter-facing report fields
above; the server sets `reporter`, `status` (`pending`), and timestamps.
Repeating an identical idempotency key/body returns the original report;
reusing the key with a different body returns `409`. Only one pending report
per user/listing is allowed; a duplicate returns `409`. Missing/invalid
authentication returns `401`, insufficient role returns `403`, and invalid
fields return `400`. Reporter responses never include moderator-only review
notes.

#### `POST /api/v1/reports/{id}/review/`

Reviews a pending report. Requires a Bearer access token and the Moderator or
PlatformAdmin role. Request:

```json
{"decision": "suspend", "review_note": "Safety concern confirmed"}
```

`decision` must be `suspend` or `dismiss`; `review_note` is required, must be
nonempty, and may not exceed 2000 characters. Success is `200 OK` with the
moderation report fields, including `reviewed_by` and `review_note`. A
`suspend` decision changes an active listing to suspended, records status
history, and creates audit events; `dismiss` marks the report dismissed.
Only pending reports can be reviewed. Unknown reports return `404`, invalid
state returns `409`, and invalid request fields return `400`.

#### `GET /api/v1/moderation/audit-events/`

Read-only, paginated audit-event list. Requires a Bearer access token and the
Moderator or PlatformAdmin role. Optional query parameters: `page` and
`page_size` (maximum 100). Success is `200 OK` with the standard paginated
envelope.

#### `GET /api/v1/moderation/audit-events/{id}/`

Read-only lookup of one event, with the same role requirement. Success is
`200 OK`; an unknown event returns `404 Not Found`.

Each audit event contains `id`, `actor` (UUID or `null`), `action`,
`target_type`, `target_id`, `reason`, and `occurred_at`. Audit routes do not
expose create, update, or delete operations.

Example audit-event object:

```json
{
  "id": "a512386a-a4e0-4308-a474-57d788eb7564",
  "actor": "84c74443-979a-4439-8be8-e47baf100c33",
  "action": "report.submitted",
  "target_type": "report",
  "target_id": "d4635e2a-a8ce-4769-b62e-d84aebce9d3e",
  "reason": "",
  "occurred_at": "2026-12-03T07:00:00Z"
}
```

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
| GET | `/api/v1/management/users/`, `/api/v1/management/users/{id}/` | PlatformAdmin or Platform Owner |
| PATCH | `/api/v1/management/users/{id}/status/` | PlatformAdmin (lower accounts only) or Platform Owner |
| POST | `/api/v1/management/users/{id}/roles/` | Platform Owner only |
| GET | `/api/v1/management/sellers/`, `/api/v1/management/sellers/{id}/` | PlatformAdmin or Platform Owner |
| POST | `/api/v1/management/sellers/{id}/suspend/`, `/api/v1/management/sellers/{id}/reinstate/` | PlatformAdmin or Platform Owner |
| GET, POST | `/api/v1/seller-applications/` | Own history; registered-user POST |
| GET | `/api/v1/seller-applications/{id}/` | Applicant or authorized PlatformAdmin |
| POST | `/api/v1/seller-applications/{id}/review/` | PlatformAdmin with action-specific permission |
| GET, POST | `/api/v1/reports/` | Scoped GET; registered-user POST |
| GET | `/api/v1/reports/{id}/` | Reporter or moderator/admin |
| POST | `/api/v1/reports/{id}/review/` | Moderator/platform admin |
| GET | `/api/v1/moderation/audit-events/`, `/api/v1/moderation/audit-events/{id}/` | Moderator/platform admin |
| GET | `/api/schema/` | OpenAPI schema JSON; no authentication required |
| GET | `/api/docs/` | Swagger UI for the OpenAPI schema; no authentication required |
| GET | `/api/redoc/` | ReDoc UI for the OpenAPI schema; no authentication required |

No hard-delete endpoint or generic HTTP method-tunneling endpoint is exposed.
Listing location is currently free-form seller-provided text; coordinate and
GIS/PostGIS search integrations are deferred. Media uploads, OTP/phone
verification, and password recovery are not implemented.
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
