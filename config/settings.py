import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"
# No fallback outside development: a missing key should stop the app.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or ("dev-only-key" if DEBUG else "")
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

# "accounts" and "web" come first so their templates override allauth's.
INSTALLED_APPS = [
    "accounts",
    "courses",
    "demo",
    "drafting",
    "exams",
    "llm",
    "practice",
    "web",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "allauth.socialaccount.providers.github",
]
MIDDLEWARE = [
    "web.middleware.HttpsRedirectMiddleware",
    "web.frame.FrameSessionMiddleware",
    "web.middleware.ContentSecurityPolicyMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "practice.locked.LockedMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "web.context.legal",
                "web.context.colour_mode",
            ]
        },
    }
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "styk",
        "USER": "styk",
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
        "HOST": os.environ.get("POSTGRES_HOST", "db"),
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Sign-in is by Google or GitHub only; there are no passwords.
AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["allauth.account.auth_backends.AuthenticationBackend"]
LOGIN_URL = "account_login"
LOGIN_REDIRECT_URL = "dashboard"
ACCOUNT_LOGOUT_REDIRECT_URL = "home"

ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*"]
ACCOUNT_EMAIL_VERIFICATION = "none"

SOCIALACCOUNT_ONLY = True
SOCIALACCOUNT_ADAPTER = "accounts.adapter.SocialAccountAdapter"
SOCIALACCOUNT_FORMS = {"signup": "accounts.forms.SignupForm"}
# Everyone new sees the sign-up page, where they confirm their age.
SOCIALACCOUNT_AUTO_SIGNUP = False
SOCIALACCOUNT_EMAIL_VERIFICATION = "none"
SOCIALACCOUNT_QUERY_EMAIL = True
# Never match a new sign-in to an existing account by email address.
SOCIALACCOUNT_EMAIL_AUTHENTICATION = False
SOCIALACCOUNT_STORE_TOKENS = False


def _provider(name, **options):
    """A provider is offered only when its credentials are set."""
    client_id = os.environ.get(f"{name}_CLIENT_ID", "")
    secret = os.environ.get(f"{name}_CLIENT_SECRET", "")
    if client_id and secret:
        options["APPS"] = [{"client_id": client_id, "secret": secret}]
    return options


SOCIALACCOUNT_PROVIDERS = {
    "google": _provider(
        "GOOGLE",
        SCOPE=["openid", "email", "profile"],
        AUTH_PARAMS={"access_type": "online"},
        OAUTH_PKCE_ENABLED=True,
    ),
    "github": _provider("GITHUB", SCOPE=["user:email"]),
}

# Who runs this copy, named on the legal pages. Both must be set for those pages to appear.
OPERATOR_NAME = os.environ.get("STYK_OPERATOR_NAME", "").strip()
CONTACT_EMAIL = os.environ.get("STYK_CONTACT_EMAIL", "").strip()
# The one account that may make and remove demonstration data. Empty turns the page off.
DEMO_OPERATOR_EMAIL = os.environ.get("STYK_DEMO_OPERATOR_EMAIL", "").strip().lower()

# Whether leaving an open question stops it raising coverage. Off for the time being;
# STYK_PAGE_AWAY_COUNTS=1 turns it back on. Copying and pasting count either way.
PAGE_AWAY_COUNTS = os.environ.get("STYK_PAGE_AWAY_COUNTS", "0") == "1"

# Paper exams: where Print Scan Grade makes the answer sheets. Both empty switches sheets off.
PSG_API_URL = os.environ.get("PSG_API_URL", "").strip().rstrip("/")
PSG_API_TOKEN = os.environ.get("PSG_API_TOKEN", "").strip()

# No email is sent yet.
EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"

LANGUAGE_CODE = "en-gb"
TIME_ZONE = "Europe/London"
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        if DEBUG
        else "whitenoise.storage.CompressedManifestStaticFilesStorage"
    }
}

# HTTPS ends at the Cloudflare tunnel.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_HSTS_SECONDS = 0 if DEBUG else 3600

# Uploads are never stored. They stay in memory in the web process (no temporary files on
# disk), then wait for the worker in UPLOAD_DIR, which is a memory-only volume.
UPLOAD_MAX_BYTES = 15 * 1024 * 1024
FILE_UPLOAD_HANDLERS = ["django.core.files.uploadhandler.MemoryFileUploadHandler"]
FILE_UPLOAD_MAX_MEMORY_SIZE = UPLOAD_MAX_BYTES + 64 * 1024
# A folder of lecture captions is many small files.
DATA_UPLOAD_MAX_NUMBER_FILES = 200
UPLOAD_DIR = os.environ.get("UPLOAD_DIR", "/uploads")

# Background work. The queue carries job numbers only, and keeps no results.
CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://redis:6379/0")
CELERY_TASK_IGNORE_RESULT = True
CELERY_TASK_SOFT_TIME_LIMIT = 8 * 60
CELERY_TASK_TIME_LIMIT = 9 * 60
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_PUBLISH_RETRY_POLICY = {"max_retries": 1}
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True

# Model use. STYK pays, within these monthly limits.
LLM_MODELS = {
    "draft": os.environ.get("LLM_MODEL_DRAFT", "claude-haiku-5-5"),
    "rewrite": os.environ.get("LLM_MODEL_REWRITE", "claude-haiku-5-5"),
    "questions": os.environ.get("LLM_MODEL_QUESTIONS", "claude-haiku-5-5"),
    "verify": os.environ.get("LLM_MODEL_VERIFY", "claude-haiku-5-5"),
    "mark": os.environ.get("LLM_MODEL_MARK", "claude-haiku-5-5"),
}
# "course" and "creator" are raised from 2 while the A level Physics course is built (owner, 17 December
# 2026). Put both back to 2 when it is finished.
LLM_MONTHLY_LIMITS_GBP = {"total": 10, "course": 5, "creator": 5, "student": 0.25}
# Prices are in dollars. Set low on purpose, so the limits err on the strict side.
LLM_USD_PER_GBP = 1.2
