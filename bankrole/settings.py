import os
from dotenv import load_dotenv
from pathlib import Path
from django.core.management.utils import get_random_secret_key

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env", override=False, interpolate=False)
DEBUG = os.getenv("BANKROLE_ENV", "local") == "local"
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR / "var")))
DATA_DIR.mkdir(parents=True, exist_ok=True)
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY")
if not SECRET_KEY and DEBUG:
    key = DATA_DIR / "local.key"
    if not key.exists():
        try:
            with os.fdopen(os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as fp:
                fp.write(get_random_secret_key())
        except FileExistsError:
            pass
    SECRET_KEY = key.read_text()
if not SECRET_KEY or (not DEBUG and len(SECRET_KEY) < 50):
    raise RuntimeError("Set an independent DJANGO_SECRET_KEY of at least 50 characters for deployment")
ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]").split(",")
INSTALLED_APPS = ["django.contrib.staticfiles", "training"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_HTTPONLY = True
ROOT_URLCONF = "bankrole.urls"
WSGI_APPLICATION = "bankrole.wsgi.application"
TEMPLATES = [
    {"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}
]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATA_DIR / "training.sqlite3",
        "OPTIONS": {"transaction_mode": "IMMEDIATE", "timeout": 15},
    }
}
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "public"
TIME_ZONE = "Asia/Seoul"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

INSTALLED_APPS += [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.admin",
    "django.contrib.messages",
]
MIDDLEWARE += [
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
]
TEMPLATES[0]["OPTIONS"] = {
    "context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]
}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
]
# A server-side session permits revoking logins on logout.
SESSION_ENGINE = "django.contrib.sessions.backends.db"
LANGUAGE_CODE = "ko-kr"
CSRF_TRUSTED_ORIGINS = [
    url for url in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",") if url
]


# The proxy must forward the HTTPS scheme correctly before enabling redirects.
SECURE_SSL_REDIRECT = not DEBUG and os.getenv("BANKROLE_SSL_REDIRECT") == "1"
SECURE_HSTS_SECONDS = 0 if DEBUG else int(os.getenv("BANKROLE_HSTS_SECONDS", "0"))
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
MIDDLEWARE.insert(1,"bankrole.middleware.PrivateResponses")
