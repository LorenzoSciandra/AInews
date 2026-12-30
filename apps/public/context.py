from django.conf import settings

from .languages import local

CLIENT_KEYS = [
    " di ",
    "Avanza di un dodicesimo della curva",
    "Cancellare interessi, salvati, cronologia di lettura e ultima visita da questo dispositivo?",
    "Dati locali cancellati.",
    "Ferma",
    "Passa al tema chiaro",
    "Passa al tema scuro",
    "Passo",
    "Passo ",
    "Pausa",
    "Preferenze salvate su questo dispositivo.",
    "Riprendi",
    "Riprendi il tracciamento",
    "Salva",
    "Salvata",
    "Segui: ",
    "Tema chiaro",
    "Tema scuro",
    "Tema seguito",
    "Traccia",
    "Traccia la curva",
    "dalla tua ultima visita, ",
]


def site_context(request):
    return {
        "public_page": bool(request.resolver_match and request.resolver_match.namespace == "public"),
        "site_languages": settings.LANGUAGES,
        "client_i18n": {k: k.replace(k.strip(), local(k.strip())) for k in CLIENT_KEYS},
        "SITE_NAME": "AI News",
        "editor_name": settings.EDITOR_NAME,
        "editor_url": settings.EDITOR_URL if settings.EDITOR_URL.startswith("https://") else "",
        "social_profiles": settings.SOCIAL_PROFILES,
        "SITE_URL": settings.SITE_URL,
        "nav_section": getattr(request, "nav_section", ""),
    }
