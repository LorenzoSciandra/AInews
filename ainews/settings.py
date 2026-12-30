"""Configurazione di AI News.

Tutti i valori sensibili arrivano dall'ambiente (o da un file `.env` locale, mai versionato).
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Carica un file .env minimale (CHIAVE=valore) senza sovrascrivere l'ambiente."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(BASE_DIR / ".env")


def env(name: str, default: str | None = None) -> str | None:
    return os.environ.get(name, default)


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "si", "sì", "on"}


DEBUG = env_bool("DJANGO_DEBUG", False)
SECRET_KEY = env("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if DEBUG or env_bool("AINEWS_TESTING"):
        SECRET_KEY = "solo-sviluppo-chiave-non-segreta"
    else:
        raise RuntimeError(
            "DJANGO_SECRET_KEY mancante: copia .env.example in .env o usa scripts/local.sh setup"
        )

ALLOWED_HOSTS = [
    h.strip() for h in env("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()
]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in env("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]
SITE_URL = env("AINEWS_SITE_URL", "http://127.0.0.1:8000").rstrip("/")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "django.contrib.sitemaps",
    "apps.jobs",
    "apps.sources",
    "apps.newsroom",
    "apps.library",
    "apps.public",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "apps.public.middleware.SecurityHeadersMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "ainews.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "builtins": ["apps.public.templatetags.multilingual"],
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.public.context.site_context",
            ],
        },
    },
]

WSGI_APPLICATION = "ainews.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB", "ainews"),
        "USER": env("POSTGRES_USER", "ainews"),
        "PASSWORD": env("POSTGRES_PASSWORD", ""),
        "HOST": env("POSTGRES_HOST", "127.0.0.1"),
        "PORT": env("POSTGRES_PORT", "5433"),
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {"connect_timeout": 5},
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "it"
LANGUAGES = [("it", "Italiano"), ("en", "English"), ("fr", "Français"), ("es", "Español"), ("de", "Deutsch")]
# Nuovi cataloghi locali con nome nativo per il menu, es. pt=Português.
for extra in env("AINEWS_EXTRA_LANGUAGES", "").split(","):
    language_code, _, language_name = extra.strip().partition("=")
    if (
        language_name
        and language_code.isascii()
        and language_code.isalpha()
        and len(language_code) in (2, 3)
        and language_code.lower() not in dict(LANGUAGES)
        and (BASE_DIR / f"apps/public/locales/{language_code.lower()}.json").is_file()
    ):
        LANGUAGES.append((language_code.lower(), language_name))
TIME_ZONE = "Europe/Rome"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / ".runtime" / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG or env_bool("AINEWS_TESTING")
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}

LOGIN_URL = "/redazione/accesso/"
LOGIN_REDIRECT_URL = "/redazione/"

# Sicurezza
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"
SECURE_COOKIES = env_bool("AINEWS_SECURE_COOKIES", not DEBUG)
SESSION_COOKIE_SECURE = SECURE_COOKIES
CSRF_COOKIE_SECURE = SECURE_COOKIES
if env_bool("AINEWS_BEHIND_HTTPS_PROXY"):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = int(env("AINEWS_HSTS_SECONDS", "3600"))

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "ainews",
    }
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"()": "ainews.logging.JsonFormatter"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "json"}},
    "root": {"handlers": ["console"], "level": env("AINEWS_LOG_LEVEL", "INFO")},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
        "httpx": {"level": "WARNING"},
        "httpcore": {"level": "WARNING"},
    },
}

# --- Parametri di AI News -------------------------------------------------------------
AINEWS = {
    # Identità del client che legge i feed. Il contatto è facoltativo e configurabile.
    "USER_AGENT": env("AINEWS_USER_AGENT", "AINewsBot/0.1 (lettore di feed; redazione AI News)"),
    "HTTP_TIMEOUT_S": float(env("AINEWS_HTTP_TIMEOUT_S", "20")),
    "DEFAULT_MAX_BYTES": int(env("AINEWS_MAX_BYTES", str(8 * 1024 * 1024))),
    "MAX_REDIRECTS": 5,
    # Lo scheduler accoda le fonti in scadenza a ogni giro (la specifica propone 5 minuti).
    "SCHEDULER_INTERVAL_S": int(env("AINEWS_SCHEDULER_INTERVAL_S", "300")),
    "JOB_LEASE_S": int(env("AINEWS_JOB_LEASE_S", "300")),
    "JOB_MAX_ATTEMPTS": int(env("AINEWS_JOB_MAX_ATTEMPTS", "5")),
    # Interruttore generale e intervallo iniziale. La console può sospendere e variare la cadenza.
    "AUTO_PUBLISH_ENABLED": env_bool("AINEWS_AUTO_PUBLISH", False),
    "AUTO_PUBLISH_HOURS": max(1, min(24, int(env("AINEWS_AUTO_PUBLISH_HOURS", "2")))),
    # Solo per prove locali: permette fonti su host privati (mai in produzione).
    "ALLOW_PRIVATE_HOSTS": env_bool("AINEWS_ALLOW_PRIVATE_HOSTS", False),
    "MAX_TODAY_STORIES": 5,
    "MAX_PER_ORIGIN_GROUP": 2,
    # Prima pagina: sotto questo numero restano in vista le storie precedenti che valgono di più.
    "MIN_TODAY_STORIES": int(env("AINEWS_MIN_TODAY", "6")),
    "MAX_HOME_STORIES": 9,
    "KEEP_DAYS": int(env("AINEWS_KEEP_DAYS", "45")),
    # Selezione: oltre questa età alla prima raccolta un documento è contesto d'archivio, non una novità.
    "CANDIDATE_WINDOW_DAYS": int(env("AINEWS_CANDIDATE_WINDOW_DAYS", "7")),
    # Un documento rinviato per capacità resta recuperabile per questi giorni, poi decade.
    "DEFERRAL_DAYS": int(env("AINEWS_DEFERRAL_DAYS", "7")),
    # Selezione del giorno proposta al curatore (fra 5 e 10).
    "SHORTLIST_SIZE": int(env("AINEWS_SHORTLIST_SIZE", "8")),
    # Risonanza: quanto una storia circola (eco fra le fonti del registro, Hacker News, Hugging Face, GitHub).
    # Ordina la selezione e recupera i rinviati ripresi altrove; non cambia i punteggi editoriali.
    "RESONANCE": {
        "network": env_bool("AINEWS_RESONANCE_NETWORK", True),
        "every_hours": int(env("AINEWS_RESONANCE_EVERY_HOURS", "2")),
        "refresh_hours": 6,
        "stories_per_run": int(env("AINEWS_RESONANCE_STORIES", "30")),
        "echo_days": 7,
        # 3 gruppi indipendenti sulla stessa chiave sono già rari: sui dati reali al primo giro, nessuno.
        "echo_high": 3,
        "hn_low": 50,
        "hn_high": 200,
        "hf_low": 20,
        "hf_high": 80,
        "gh_low": 50,
        "gh_high": 300,
        "weight": 4,
        # Il bonus nella selezione vale solo se la misura ha meno di tante ore (il giro passa ogni 2).
        "valid_hours": 24,
        "rescue_min_groups": 2,
        "rescue_per_day": int(env("AINEWS_RESONANCE_RESCUE_PER_DAY", "5")),
    },
    # Redazione assistita: spenta perché ogni bozza ha un costo. Non pubblica mai da sola.
    "ASSISTANT": {
        "enabled": env_bool("AINEWS_ASSISTANT", False),
        "model": env("AINEWS_ASSISTANT_MODEL", "claude-opus-5-5"),
        "effort": env("AINEWS_ASSISTANT_EFFORT", "high"),
        "fallbacks": env_bool("AINEWS_ASSISTANT_FALLBACKS", True),
        # Bozze preparate in automatico ogni giorno per la selezione del giorno (0 = nessuna).
        "daily_drafts": int(env("AINEWS_ASSISTANT_DAILY", "0")),
        # Unico automatismo di pubblicazione: link al codice comparso su una storia già pubblicata.
        "auto_minor": env_bool("AINEWS_AUTO_MINOR", False),
    },
    # Redazione automatica a cinque agenti (docs/REDAZIONE-AUTOMATICA.md).
    "AGENTS": {
        # locale (gratuito, sul computer) · claude (a pagamento, richiede anche AINEWS_ASSISTANT) · spento
        "engine": env("AINEWS_AGENTS_ENGINE", "spento"),
        # 1 prepara bozze · 2 pubblica le storie non delicate che superano ogni controllo.
        # I temi delicati restano sempre a una persona.
        "level": max(1, min(2, int(env("AINEWS_AGENTS_LEVEL", "1")))),
        "per_cycle": max(1, int(env("AINEWS_AGENTS_PER_CYCLE", "2"))),
        "daily": max(1, int(env("AINEWS_AGENTS_DAILY", "4"))),
        "server": BASE_DIR / ".runtime/modello/env/bin/llama-server",
        "model": BASE_DIR / ".runtime/modello/modello.gguf",
        "model_name": "Qwen3.5-4B",
        "port": int(env("AINEWS_AGENTS_PORT", "8091")),
        "threads": int(env("AINEWS_AGENTS_THREADS", "4")),
        "context": 8192,
        "start_timeout": 180,
        "ask_timeout": 900,
    },
}

# Il worker usa un interprete separato con i modelli installati localmente.
LOCAL_TRANSLATION = env_bool(
    "AINEWS_LOCAL_TRANSLATION", (BASE_DIR / ".runtime/translation/venv/bin/python").exists()
)

# Preparazione dei file locali. Nessuna pubblicazione verso servizi social.
SOCIAL_ROOT = BASE_DIR / ".runtime" / "social"
SOCIAL_EXPORT = env_bool("AINEWS_SOCIAL_EXPORT", True)
ORIGINALS_NETWORK = env_bool("AINEWS_ORIGINALS_NETWORK", False)

# Chi firma le storie: una persona con una pagina che la presenta. Vuoto: firma la redazione.
EDITOR_NAME = env("AINEWS_EDITOR_NAME", "").strip()
EDITOR_URL = env("AINEWS_EDITOR_URL", "").strip()
# Programmi che raccolgono testi per addestrare modelli. Chi cita nelle risposte resta sempre ammesso.
AI_TRAINING_ALLOWED = env_bool("AINEWS_AI_TRAINING", False)

# Riferimenti pubblici, senza credenziali o incorporamenti di terze parti.
SOCIAL_PROFILES = {}
for network in ("Instagram", "LinkedIn", "YouTube", "Bluesky"):
    profile = env(f"AINEWS_{network.upper()}_URL", "").strip()
    if profile.startswith("https://"):
        SOCIAL_PROFILES[network] = profile
