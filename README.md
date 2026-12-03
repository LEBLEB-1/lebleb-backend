# Lebleb backend

Django REST Framework backend for the Ethiopia-focused Lebleb marketplace.
This modular monolith includes the ERD models, JWT authentication, Group
based role authorization, seller approval, listing lifecycle, reporting, and
moderation API workflows.

## Architecture

- `config/settings/base.py` holds shared Django, DRF, and PostgreSQL settings,
  with PostGIS available as an opt-in.
- `apps/auth/accounts.User` extends Django's `AbstractUser`, keeps username as
  the authentication identifier, and uses a UUID primary key. It includes a
  unique phone contact (nullable for existing username-only accounts), a
  verification timestamp, and record timestamps.
- Running migrations creates the `PlatformAdmins`, `Moderators`,
  `RegisteredUsers`, and `ApprovedSellers` Django Groups. Registration grants
  only `RegisteredUsers`; moderator/admin approval of a seller application
  creates the seller profile and grants `ApprovedSellers`. API permissions
  check explicit Group membership and listing ownership. A Platform Admin is
  not automatically a Django staff user or superuser.
- Diagram entities are organized across `apps/auth/sellers`, `apps/categories`,
  `apps/locations`, `apps/listings`, and `apps/moderation`. Seller application
  records capture profile details and review metadata.
- `apps/common` contains shared authorization, pagination, idempotency,
  conflict handling, and the public liveness check. Guest-accessible endpoints
  explicitly opt into public access; protected endpoints require their role.
- GIS is opt-in through `ENABLE_GIS`. With it disabled, local development uses
  PostgreSQL without loading GeoDjango or requiring GDAL. Enabling it switches
  to PostGIS and requires the native GIS libraries. Until then, listing
  coordinates are stored as validated latitude/longitude decimals without
  spatial indexing or radius queries. The health endpoint checks process
  availability only and does not claim that PostgreSQL is reachable.
- API authentication uses short-lived JWT Bearer access tokens and rotating,
  revocable refresh tokens. Phone verification/OTP, password recovery, uploads,
  and spatial radius search are not implemented in this stage.

## Current model inventory

- Accounts: `User`; role groups are Django Groups, not separate role tables.
- Sellers: `SellerApplication` and `SellerProfile`; PlatformAdmins with
  application-specific Django permissions approve or reject applications.
- Taxonomy and locations: `Category` and hierarchical `Area`.
- Listings: `Listing`, `ListingImage`, and `ListingStatusHistory`.
- Moderation: `Report` and `AuditEvent`.
- Common: `IdempotencyRecord` for replay-safe listing, seller-application, and
  report creation.

All business models use UUID primary keys. Migrations create the tables and
role groups, but do not seed marketplace categories or areas. Seller
applications collect the seller profile details plus application status and
review metadata. Service functions in each domain module own important
business transactions; API views handle request/response concerns.

## Requirements

- Windows 10/11 x64 and Python 3.12+
- PostgreSQL for local development
- PostGIS and OSGeo4W GDAL, GEOS, and PROJ libraries only when enabling GIS

Docker is optional during local development. The Docker Compose setup is
documented at the end for a later deployment/launch phase.

## Configure environment

From this directory, create a local environment file if one does not already
exist:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Replace `DJANGO_SECRET_KEY` and `DB_PASSWORD` in `.env` before use. Generate a
secret with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Keep `.env` local; it is excluded from Git. The example password is for local
development only.

## Native Windows development

### Start development now (GIS disabled)

Keep `ENABLE_GIS=False` in `.env` (or omit it; false is the default). This uses
the regular PostgreSQL backend, so GDAL, GEOS, and the PostGIS extension are
not needed yet. In pgAdmin, create a local database and login role matching
`DB_NAME`, `DB_USER`, and `DB_PASSWORD` in `.env`.

Activate the existing workspace virtual environment and install dependencies:

```powershell
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements\dev.txt
```

For a fresh checkout, create and activate `.venv` instead:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements\dev.txt
```

Ensure `.env` uses `DB_HOST=localhost` and matches the local PostgreSQL role
and database created above. Then run:

```powershell
python manage.py check --settings=config.settings.development
python manage.py migrate --settings=config.settings.development
python manage.py runserver --settings=config.settings.development
```

The health endpoint is `http://127.0.0.1:8000/api/v1/health/`. Open
`http://127.0.0.1:8000/api/docs/` for the interactive Swagger API. The versioned
API is mounted at `/api/v1/`.

### Enable GIS later

When location features are ready, install PostGIS matching your PostgreSQL
version and install OSGeo4W with GDAL selected. See the [PostGIS Windows
guide](https://postgis.net/documentation/getting_started/install_windows/) and
[Django's GeoDjango Windows
guide](https://docs.djangoproject.com/en/6.1/ref/contrib/gis/install/#windows).
Set `ENABLE_GIS=True` in `.env`, then configure `GDAL_LIBRARY_PATH`,
`GEOS_LIBRARY_PATH`, `GDAL_DATA`, `PROJ_LIB`, and `PATH` using the paths from
your OSGeo4W installation. Restart the terminal and run migrations/checks
again. The settings then switch to GeoDjango and PostGIS.

## Later: Docker Compose

When preparing the project for launch, Docker Desktop can run the app with its
own PostGIS and GIS libraries. Copy/configure `.env`, start Docker Desktop, then:

```powershell
docker compose build
docker compose up -d
docker compose run --rm web python manage.py migrate
```

Stop the containers while retaining database data with `docker compose down`.

## Tests and Django commands

With the development dependencies installed and `.env` configured, run:

```powershell
pytest
python manage.py check --settings=config.settings.development
python manage.py makemigrations --check --dry-run --settings=config.settings.test
```

The test settings use in-memory SQLite and omit GIS app initialization so the
health test can run without a database service or native GDAL/GEOS libraries.
With `ENABLE_GIS=False`, development uses regular PostgreSQL and does not
require PostGIS or GDAL/GEOS. Applying migrations still requires a reachable
PostgreSQL database. When `ENABLE_GIS=True`, PostGIS and the native GIS
libraries are required.

## API endpoints and roles

- Authentication: `POST auth/register/`, `POST auth/login/`,
  `POST auth/token/refresh/`, `POST auth/token/verify/`, `POST auth/logout/`,
  and `GET auth/me/`.
- Public discovery: public read endpoints for categories, areas, seller
  profiles, and active/unexpired listings. Listing browsing supports
  category/area filters, text
  search, and ordering. `GET /api/v1/discovery/summary/` combines active
  categories and a filtered, paginated listing page for discovery screens.
  Public coordinates are approximate.
- Areas: PlatformAdmins/Owner can add hierarchical locations at
  `POST /api/v1/areas/`; sellers select the returned area UUID when creating a
  listing.
- Seller workflows: registered users submit applications; authorized platform
  admins approve or reject them. Approved sellers create and edit their own
  listings and use explicit `mark-sold` and `withdraw` actions.
- Moderation: registered users submit reasoned listing reports; moderators and
  platform admins review reports and can suspend listings. Audit events are
  available only to those moderation roles.
- Documentation: `/api/schema/`, `/api/docs/`, and `/api/redoc/`.

There are no hard-delete endpoints. Listing expiry is computed on the server,
and public queries require both active status and future expiry, independent of
any cleanup job. PostGIS/GDAL and radius search remain deferred.
Listing, seller-application, and report creation require an `Idempotency-Key`;
retries with the same key and payload return the original resource, while a
different payload with that key returns HTTP 409.

See [the API and role flow guide](docs/api-and-role-flows.md) for the endpoint
matrix, role access, business flows, and Windows PowerShell smoke checks. The
API/service contract inventory is at
`.github/modernize/assessment/engines/facts/api-service-contracts.md`.

### Try the API from Windows

Start the development server as described above, then in another PowerShell
window call a few public endpoints:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/
Invoke-RestMethod http://127.0.0.1:8000/api/v1/categories/
Invoke-RestMethod http://127.0.0.1:8000/api/v1/listings/
```

Use Postman Authorization → Bearer Token with the `access` token from
`POST /api/v1/auth/login/`. Refresh tokens using
`POST /api/v1/auth/token/refresh/`; token rotation returns a replacement refresh
token that must be saved. Logout requires the access token plus its refresh
token in the JSON body. API clients do not need a CSRF cookie; Django admin and
browser-session forms retain CSRF protection. See
[the complete API/Postman contract](docs/api/api_endpoints_contract.md).

The initial `accounts` migration is at
`apps/auth/accounts/migrations/0001_initial.py`. The added phone and timestamp
fields are applied by the next accounts migration. Do not change
`AUTH_USER_MODEL` after applying migrations without a planned data migration.

The role groups are added by
`apps/auth/accounts/migrations/0002_create_role_groups.py`.
After migrating, inspect them with:

```powershell
python manage.py shell --settings=config.settings.development -c "from django.contrib.auth.models import Group; print(list(Group.objects.order_by('name').values_list('name', flat=True)))"
```

Authentication identifies users by username through Django's configured
backend. `PlatformAdmins` membership does not make a user a staff user or
superuser; Django superusers also need explicit Groups for API role checks.
