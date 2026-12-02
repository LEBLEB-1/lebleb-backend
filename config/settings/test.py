from .base import *  # noqa: F403


ENABLE_GIS = False
INSTALLED_APPS = [  # noqa: F405
    app for app in INSTALLED_APPS if app != "django.contrib.gis"  # noqa: F405
]
DATABASES = {  # noqa: F405
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}
DEBUG = True
ALLOWED_HOSTS = ["testserver"]
