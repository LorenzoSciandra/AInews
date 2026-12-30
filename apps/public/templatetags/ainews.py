from django import template
from django.utils.text import slugify

register = template.Library()


@register.filter
def topic_slugs(story):
    return " ".join(t.slug for t in story.topics.all())


@register.filter
def entity_slugs(story):
    return " ".join(e.slug for e in story.entities.all())


@register.filter
def css_slug(value):
    return slugify(str(value))


@register.filter
def paragraphs(text):
    return [p.strip() for p in (text or "").split("\n\n") if p.strip()]


@register.filter
def get_item(mapping, key):
    try:
        return mapping.get(key)
    except AttributeError:
        return None


@register.filter
def lang_label(code):
    return {"it": "Italiano", "en": "Inglese"}.get(code, code)


# --- Anteprime delle spiegazioni visive ---


@register.filter
def mini_row(index, rows):
    """Altezza di una barra nell'anteprima: il gruppo resta centrato con 2, 3 o 4 righe."""
    n = min(len(rows), 4)
    return round(48 - (n * 22 - 10) / 2 + int(index) * 22, 1)


@register.filter
def mini_width(pct):
    return round(max(float(pct), 1.5) * 2.4, 1)


@register.filter
def mini_gap(nodes):
    return round(200 / max(1, len(nodes) - 1), 1)


@register.filter
def mini_col(index, nodes):
    return round(20 + int(index) * mini_gap(nodes), 1)


# --- Copertina ------------------------------------------------------------------------------

# Il tema mostrato in copertina: il più specifico fra quelli della storia. «Modelli e agenti»
# e «Imparare» descrivono quasi tutto, quindi cedono il posto a un tema più preciso.
GENERIC_TOPICS = {"modelli-agenti", "imparare", "ricerca"}

# Un nodo torico (p, q) per tema: un motivo grafico riconoscibile, senza valore di prova.
COVER_FIGURES = {
    "matematica": (2, 3, "Nodo a trifoglio"),
    "modelli-agenti": (2, 5, "Nodo a cinque lobi"),
    "benchmark": (3, 4, "Nodo torico (3, 4)"),
    "ricerca": (2, 7, "Nodo torico (2, 7)"),
    "agi-sicurezza": (3, 5, "Nodo torico (3, 5)"),
    "politica": (2, 9, "Nodo torico (2, 9)"),
    "infrastrutture": (3, 7, "Nodo torico (3, 7)"),
    "applicazioni": (4, 5, "Nodo torico (4, 5)"),
    "lavoro-societa": (3, 8, "Nodo torico (3, 8)"),
    "imparare": (2, 3, "Nodo a trifoglio"),
}


@register.filter
def main_topic(story):
    topics = list(story.topics.all())
    if not topics:
        return None
    specific = [t for t in topics if t.slug not in GENERIC_TOPICS]
    return (specific or topics)[0]


@register.filter
def cover_figure(topic):
    p, q, name = COVER_FIGURES.get(getattr(topic, "slug", ""), (2, 3, "Nodo a trifoglio"))
    return {"p": p, "q": q, "name": name}


@register.filter
def resonance_flag(story):
    """«Molto discussa, poco verificata» o «solida ma ignorata»; vuoto negli altri casi."""
    from apps.newsroom.resonance import profile

    return profile(story)


@register.filter
def resonance_coverage(story):
    """Data e copertura della misura: un dato mancante non è una risonanza nulla."""
    from datetime import datetime

    from django.utils import timezone

    d = story.resonance_details or {}
    names = {"hn": "Hacker News", "hf": "Hugging Face", "github": "GitHub"}
    labels = {
        "trovato": "trovato",
        "nessun_riscontro": "nessun riscontro",
        "errore": "errore",
        "non_applicabile": "non applicabile",
    }
    parts = [f"misura esterna {d.get('misura', 'non registrata')}"]
    if d.get("rete_at"):
        when = timezone.localtime(datetime.fromisoformat(d["rete_at"]))
        parts.append(f"ultima riuscita {when:%d/%m %H:%M}")
    esiti = d.get("esiti") or {}
    if esiti:
        parts.append(", ".join(f"{names.get(k, k)} {labels.get(v, v)}" for k, v in sorted(esiti.items())))
    if story.resonance_at:
        parts.append(f"calcolata {timezone.localtime(story.resonance_at):%d/%m %H:%M}")
    return " · ".join(parts)


@register.filter
def explainer(text):
    """La spiegazione visiva della revisione, pronta da disegnare; None se manca o non è valida."""
    from apps.public.explainers import build

    return build(text or "")


@register.filter
def title_em(title):
    """Mette in corsivo l'ultima parola del titolo, come nella testata. Il testo resta sicuro."""
    from django.utils.html import conditional_escape, format_html
    from django.utils.safestring import mark_safe

    text = str(title or "").strip()
    head, _, last = text.rpartition(" ")
    core = last.rstrip(".,;:!?»”\"')")
    if not head or len(core) < 4 or not core.isalpha():
        return conditional_escape(text)
    tail = last[len(core) :]
    return mark_safe(conditional_escape(head) + " " + format_html("<em>{}</em>{}", core, tail))


@register.filter
def reading_minutes(text, wpm=200):
    """Minuti di lettura stimati, almeno uno."""
    words = len(str(text or "").split())
    return max(1, round(words / int(wpm)))


@register.filter
def title_size(title):
    """Classe di dimensione per titoli lunghi: la copertina resta leggibile anche senza titolo breve."""
    n = len(str(title or ""))
    return "t-long" if n > 80 else "t-mid" if n > 48 else "t-short"


@register.filter
def first_sentence(text):
    """Prima frase di un paragrafo già tradotto (le traduzioni sono per paragrafo intero)."""
    from apps.public.quick import first_sentence as first

    return first(text)
