# API & Service Communication Contracts

The Lebleb backend exposes a versioned REST API for accounts, seller approval, listings, taxonomy, locations, and moderation. It is deployed as one application; module-to-module business calls are synchronous Python service-function calls.

## Service Catalog

| Service | Port | Category | Purpose |
|---|---:|---|---|
| Lebleb Django API | 8000 (local development) | API Layer and Business | Serves versioned REST endpoints and executes domain workflows in a modular monolith |
| PostgreSQL | 5432 (local development default) | Infrastructure | Persists accounts, seller profiles, categories, areas, listings, reports, and audit events |

The Django modules are not independently deployable services. No API gateway, message broker, cache, or scheduled worker is configured in this stage.

## API Endpoints Inventory

The public API version is selected by the `/api/v1/` URL namespace.

| Service / module | Method | Path | Request Type | Response Type |
|---|---|---|---|---|
| Common | GET | `/api/v1/health/` | None | Health response |
| Listings / discovery | GET | `/api/v1/discovery/summary/` | Optional category, area, search, ordering, and pagination query parameters | Active categories and paginated public ListingReadSerializer results |
| Accounts | POST | `/api/v1/auth/register/` | RegistrationSerializer | UserSerializer |
| Accounts | POST | `/api/v1/auth/login/` | LoginSerializer | JWT access/refresh tokens and UserSerializer |
| Accounts | POST | `/api/v1/auth/token/refresh/` | Refresh token | Rotated JWT access/refresh tokens |
| Accounts | POST | `/api/v1/auth/token/verify/` | JWT token | Empty JSON object |
| Accounts | POST | `/api/v1/auth/logout/` | LogoutSerializer with the user's refresh token | 204 No Content |
| Accounts | GET | `/api/v1/auth/me/` | Bearer JWT access token | UserSerializer |
| Categories | GET | `/api/v1/categories/`, `/api/v1/categories/{id}/` | Page or UUID path parameter | CategorySerializer |
| Locations | GET | `/api/v1/areas/`, `/api/v1/areas/{id}/` | Page or UUID path parameter | AreaSerializer |
| Sellers | GET | `/api/v1/sellers/`, `/api/v1/sellers/{id}/` | Page or UUID path parameter | SellerProfileSerializer |
| Listings | GET | `/api/v1/listings/`, `/api/v1/listings/{id}/` | Page, UUID path, optional category/area/q/ordering query | ListingReadSerializer |
| Listings | POST | `/api/v1/listings/` | ListingCreateSerializer | ListingReadSerializer |
| Listings | PATCH | `/api/v1/listings/{id}/` | ListingUpdateSerializer and UUID path | ListingReadSerializer |
| Listings | POST | `/api/v1/listings/{id}/mark-sold/`, `/api/v1/listings/{id}/withdraw/` | UUID path | ListingReadSerializer |
| Sellers | GET | `/api/v1/seller-applications/`, `/api/v1/seller-applications/{id}/` | Page or UUID path parameter | SellerApplicationSerializer |
| Sellers | POST | `/api/v1/seller-applications/` | SellerApplicationSerializer | SellerApplicationSerializer |
| Sellers | POST | `/api/v1/seller-applications/{id}/review/` | ReviewSellerApplicationSerializer | SellerApplicationSerializer |
| Moderation | GET | `/api/v1/reports/`, `/api/v1/reports/{id}/` | Page or UUID path parameter | ReportSerializer or ReportModerationSerializer |
| Moderation | POST | `/api/v1/reports/` | ReportSerializer | ReportSerializer |
| Moderation | POST | `/api/v1/reports/{id}/review/` | ReviewReportSerializer | ReportModerationSerializer |
| Moderation | GET | `/api/v1/moderation/audit-events/`, `/api/v1/moderation/audit-events/{id}/` | Page or UUID path parameter | AuditEventSerializer |

The API uses standard DRF validation and error responses. Invalid inputs return 400, missing/invalid JWT credentials return 401, an authenticated user without the required role receives 403, missing/ineligible resources return 404, state conflicts return 409, and throttled requests return 429. Listing, seller-application, and report creates require `Idempotency-Key`; same-key/same-payload retries replay the original resource and changed-payload reuse returns 409.

## Management & Observability Endpoints

| Service | Endpoint | Custom Metrics |
|---|---|---|
| Lebleb Django API | `GET /api/v1/health/` | None; liveness only, does not check database connectivity |
| Lebleb Django API | `/api/schema/`, `/api/docs/`, `/api/redoc/` | None; OpenAPI schema and interactive documentation |

## DTOs & Contracts

Request/response serializer contracts include `RegistrationSerializer`, `LoginSerializer`, `UserSerializer`, `CategorySerializer`, `AreaSerializer`, `SellerProfileSerializer`, `SellerApplicationSerializer`, `ReviewSellerApplicationSerializer`, `ListingCreateSerializer`, `ListingUpdateSerializer`, `ListingReadSerializer`, `ReportSerializer`, `ReviewReportSerializer`, `ReportModerationSerializer`, and `AuditEventSerializer`. Request serializers validate incoming data; server-owned fields such as roles, listing owner, status, and expiry are not client writable. Public listing coordinates are an approximate projection, while the owner receives precise stored coordinates. Seller review notes are excluded from applicant responses; rejection reasons are applicant-visible. Moderation report notes are not included in reporter-facing responses.

The serializers are mutable DRF serializers. OpenAPI is generated from these serializers with drf-spectacular. There are no gateway aggregation DTOs, protobuf contracts, or GraphQL schemas.

## Communication Patterns

- HTTP requests and responses are synchronous JSON over Django REST Framework.
- Controllers call domain services in-process; service functions use transactional ORM operations against PostgreSQL.
- No inter-service REST/gRPC, asynchronous messaging, retry/circuit-breaker policy, service discovery, or client-side load balancing is configured.
- `expire_due_listings` is a bounded service function, but no scheduler/worker currently invokes it. Visibility remains correct because public reads filter by status and `expires_at`.
- API authentication uses JWT Bearer access tokens (15-minute lifetime) and rotating, blacklist-backed refresh tokens (one-day lifetime). Logout revokes refresh tokens; issued access tokens remain usable until expiry. Authorization checks explicit Django Group membership and listing ownership. Registration only adds the `RegisteredUsers` Group; seller approval explicitly grants `ApprovedSellers` while retaining `RegisteredUsers`. PlatformAdmins receive seller review/view/approve/reject Django permissions through a migration; moderators do not receive seller-approval permissions. API unsafe methods do not use cookie authentication and do not require CSRF tokens; Django admin retains CSRF middleware.
- Development runs on local HTTP. Production settings redirect to HTTPS and enable secure cookies/HSTS; the deployment must provide TLS termination.
- Pagination is page-number based, capped at 100 results per page. Anonymous and authenticated API requests are throttled.
- Idempotency records scope keys to actor and operation and persist the request fingerprint and created resource identifier; no expiry/retention cleanup is configured yet.

## Service Technology Matrix

| Service | Web | Data Access | Discovery | Gateway | Health | Cache | Metrics |
|---|---|---|---|---|---|---|---|
| Lebleb Django API | Django REST Framework | Django ORM / PostgreSQL | None | None | Custom liveness endpoint | None | None |
| PostgreSQL | N/A | PostgreSQL | N/A | N/A | Database-native | N/A | Not configured |

## Service Communication Sequence

The diagram shows user onboarding, seller review, listing creation, and guest discovery; internal domain calls remain in the same API process.

<!-- mermaid-checked: every participant uses `participant Id as "Label"`, no \n in aliases/messages/notes, every alt/opt/loop closed by end, no `:` inside any alias -->
```mermaid
sequenceDiagram
    participant Client as "Browser Client"
    participant API as "Django REST API"
    participant AccountSvc as "Account Service"
    participant SellerSvc as "Seller Service"
    participant ListingSvc as "Listing Service"
    participant Moderator as "Moderator Client"
    participant DB as "PostgreSQL"

    Client->>API: POST /api/v1/auth/register/
    API->>AccountSvc: register_user
    AccountSvc->>DB: create user and RegisteredUsers group
    DB-->>AccountSvc: persisted account
    AccountSvc-->>API: UserSerializer
    API-->>Client: 201 user response
    Client->>API: POST /api/v1/auth/login/
    API-->>Client: JWT access and refresh tokens
    Client->>API: POST /api/v1/seller-applications/
    API->>SellerSvc: submit_seller_application
    SellerSvc->>DB: create pending application
    DB-->>SellerSvc: persisted application
    SellerSvc-->>API: SellerApplicationSerializer
    API-->>Client: 201 pending application
    Moderator->>API: POST application review approve
    API->>SellerSvc: review_seller_application
    SellerSvc->>DB: create profile grant role and audit
    DB-->>SellerSvc: approval transaction committed
    SellerSvc-->>API: approved application
    API-->>Moderator: 200 approved response
    Client->>API: POST /api/v1/listings/
    API->>ListingSvc: create_listing
    ListingSvc->>DB: create listing expiry history and audit
    DB-->>ListingSvc: persisted listing
    ListingSvc-->>API: ListingReadSerializer
    API-->>Client: 201 listing response
    Client->>API: GET /api/v1/listings/
    API->>ListingSvc: apply active unexpired public filter
    ListingSvc->>DB: query listings and seller profiles
    DB-->>ListingSvc: eligible listing page
    ListingSvc-->>API: approximate public listing response
    API-->>Client: 200 paginated results
```
