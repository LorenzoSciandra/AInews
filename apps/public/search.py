"""Ricerca e filtri combinabili: OR fra valori dello stesso filtro, AND fra filtri distinti."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from urllib.parse import urlencode

from django.contrib.postgres.search import SearchQuery, SearchRank
from django.db.models import F, Q, QuerySet
from django.urls import reverse
from django.utils.translation import get_language

from apps.newsroom.models import EVIDENCE_STATES, FORMATS, GEOS, SECTORS, Story, Topic
from apps.newsroom.seed import SYNONYMS

from .languages import catalog

MULTI_FILTERS = {
    "tema": ("Tema", "topics__slug"),
    "formato": ("Formato", "format"),
    "evidenza": ("Evidenza", "evidence_status"),
    "settore": ("Settore", "sector"),
    "luogo": ("Luogo", "geo"),
    "raccolta": ("Raccolta", "collection"),
}
FLAG_FILTERS = {"codice": ("Codice disponibile", "has_code"), "pesi": ("Pesi disponibili", "has_weights")}
LEVEL_VALUES = {"breve", "capire", "tecnico"}


def expand_terms(q: str) -> list[str]:
    q = q.strip()
    terms = [q]
    for word in q.lower().split():
        for syn in SYNONYMS.get(word, []):
            if syn not in terms:
                terms.append(syn)
    return terms


def search_stories(qs: QuerySet, q: str) -> QuerySet:
    terms = expand_terms(q)
    tsq = None
    for term in terms:
        part = (
            SearchQuery(term, config="italian", search_type="websearch")
            | SearchQuery(term, config="english", search_type="websearch")
            | SearchQuery(term, config="simple", search_type="plain")
        )
        tsq = part if tsq is None else tsq | part
    exact = (
        Q(keys__key__icontains=q)
        | Q(published_revision__title__icontains=q)
        | Q(story_documents__document__authors__icontains=q)
        | Q(entities__name__icontains=q)
        | Q(entities__synonyms__icontains=q)
    )
    if get_language() != "it":
        originals = [
            text
            for text, translated in catalog(get_language()).items()
            if q.casefold() in translated.casefold()
        ]
        exact |= (
            Q(published_revision__title__in=originals)
            | Q(published_revision__in_breve__in=originals)
            | Q(topics__name__in=originals)
        )
    ids = set(qs.filter(search_vector=tsq).values_list("pk", flat=True)) | set(
        qs.filter(exact).values_list("pk", flat=True)
    )
    return qs.filter(pk__in=ids).annotate(rank=SearchRank(F("search_vector"), tsq))


@dataclass
class Chip:
    label: str
    value_label: str
    remove_url: str


def _parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


class StoryFilters:
    """Legge i filtri dall'URL e li riscrive: il link è sempre riproducibile."""

    def __init__(self, params, base_path: str = ""):
        self.base_path = base_path or reverse("public:explore")
        self.q = (params.get("q") or "").strip()[:200]
        self.multi = {}
        for key in MULTI_FILTERS:
            values = []
            for raw in params.getlist(key):
                values.extend(v.strip() for v in raw.split(",") if v.strip())
            self.multi[key] = list(dict.fromkeys(values))
        self.flags = {key: params.get(key) in {"1", "si", "true"} for key in FLAG_FILTERS}
        self.dal = _parse_date(params.get("dal", ""))
        self.al = _parse_date(params.get("al", ""))
        self.ordine = (
            params.get("ordine")
            if params.get("ordine") in {"recenti", "rilevanza"}
            else ("rilevanza" if self.q else "recenti")
        )
        self.livello = params.get("livello") if params.get("livello") in LEVEL_VALUES else ""

    def params(self, **override) -> dict:
        data = {}
        if self.q:
            data["q"] = self.q
        for key, values in self.multi.items():
            if values:
                data[key] = values
        for key, on in self.flags.items():
            if on:
                data[key] = "1"
        if self.dal:
            data["dal"] = self.dal.isoformat()
        if self.al:
            data["al"] = self.al.isoformat()
        if self.ordine != ("rilevanza" if self.q else "recenti"):
            data["ordine"] = self.ordine
        if self.livello:
            data["livello"] = self.livello
        data.update(override)
        return {k: v for k, v in data.items() if v not in (None, "", [])}

    def url(self, **override) -> str:
        query = urlencode(self.params(**override), doseq=True)
        return f"{self.base_path}?{query}" if query else self.base_path

    def without(self, key: str, value: str | None = None) -> str:
        data = self.params()
        if value is not None and isinstance(data.get(key), list):
            data[key] = [v for v in data[key] if v != value]
        else:
            data.pop(key, None)
        query = urlencode({k: v for k, v in data.items() if v}, doseq=True)
        return f"{self.base_path}?{query}" if query else self.base_path

    @property
    def active(self) -> bool:
        return bool(self.q or any(self.multi.values()) or any(self.flags.values()) or self.dal or self.al)

    def apply(self, qs: QuerySet) -> QuerySet:
        for key, (_label, field) in MULTI_FILTERS.items():
            values = self.multi[key]
            if values:
                qs = qs.filter(**{f"{field}__in": values})
        for key, (_label, field) in FLAG_FILTERS.items():
            if self.flags[key]:
                qs = qs.filter(**{field: True})
        if self.dal:
            qs = qs.filter(
                Q(event_date__gte=self.dal)
                | Q(event_date__isnull=True, last_public_change_at__date__gte=self.dal)
            )
        if self.al:
            qs = qs.filter(
                Q(event_date__lte=self.al)
                | Q(event_date__isnull=True, last_public_change_at__date__lte=self.al)
            )
        if self.q:
            qs = search_stories(qs, self.q)
        qs = qs.distinct()
        if self.ordine == "rilevanza" and self.q:
            return qs.order_by("-rank", "-last_public_change_at")
        return qs.order_by(F("event_date").desc(nulls_last=True), "-last_public_change_at")

    def chips(self) -> list[Chip]:
        labels = {
            "tema": dict(Topic.objects.values_list("slug", "name")),
            "formato": dict(FORMATS),
            "evidenza": dict(EVIDENCE_STATES),
            "settore": dict(SECTORS),
            "luogo": dict(GEOS),
            "raccolta": dict(Story.Collection.choices),
        }
        chips = []
        if self.q:
            chips.append(Chip("Ricerca", f"«{self.q}»", self.without("q")))
        for key, values in self.multi.items():
            for v in values:
                chips.append(Chip(MULTI_FILTERS[key][0], labels[key].get(v, v), self.without(key, v)))
        for key, on in self.flags.items():
            if on:
                chips.append(Chip(FLAG_FILTERS[key][0], "sì", self.without(key)))
        if self.dal:
            chips.append(Chip("Dal", self.dal.strftime("%d/%m/%Y"), self.without("dal")))
        if self.al:
            chips.append(Chip("Al", self.al.strftime("%d/%m/%Y"), self.without("al")))
        return chips

    def is_selected(self, key: str, value: str) -> bool:
        return value in self.multi.get(key, [])
