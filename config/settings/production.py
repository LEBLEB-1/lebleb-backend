import os
import dj_database_url
from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403

DEBUG = False

if not SECRET_KEY:  # noqa: F405
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set in production.")

if not ALLOWED_HOSTS:  # noqa: F405
    raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS must be set in production.")

# 1. Force production Postgres URL enforcement here 
prod_db_url = os.environ.get("DATABASE_URL")
if prod_db_url:
    DATABASES["default"].update(  # noqa: F405
        dj_database_url.parse(
            prod_db_url,
            conn_max_age=env.int("DB_CONN_MAX_AGE", default=60),  # noqa: F405
            ssl_require=True
        )
    )
    # Ensure standard Postgres vs PostGIS backend overrides stick in production
    DATABASES["default"]["ENGINE"] = (  # noqa: F405
        "django.contrib.gis.db.backends.postgis"
        if ENABLE_GIS  # noqa: F405
        else "django.db.backends.postgresql"
    )

# 2. Production Security Handlers
USE_X_FORWARDED_HOST = env.bool("USE_X_FORWARDED_HOST", default=True)  # noqa: F405
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)  # noqa: F405
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=31536000)  # noqa: F405
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool(  # noqa: F405
    "SECURE_HSTS_INCLUDE_SUBDOMAINS",
    default=True,
)
SECURE_HSTS_PRELOAD = env.bool("SECURE_HSTS_PRELOAD", default=False)  # noqa: F405
