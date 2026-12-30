from datetime import timedelta
from urllib.parse import urlsplit

from django.db import models
from django.utils import timezone


class Source(models.Model):
    """Registro delle fonti: cosa leggiamo, a quali condizioni e con quale salute."""

    class Kind(models.TextChoices):
        FEED = "feed", "Feed RSS/Atom"
        GITHUB_RELEASES = "github_releases", "API GitHub · release"
        ARXIV_QUERY = "arxiv_query", "API arXiv · ricerca mirata"
        MANUAL = "manuale", "Inserimento manuale"

    class Status(models.TextChoices):
        ACTIVE = "attiva", "Attiva (automatica)"
        MANUAL = "manuale", "Manuale"
        CANDIDATE = "candidata", "Candidata"
        SUSPENDED = "sospesa", "Sospesa"

    class Role(models.TextChoices):
        RESEARCH = "ricerca", "Archivio di ricerca"
        PRODUCER = "produttore", "Produttore o laboratorio"
        INSTITUTION = "istituzione", "Istituzione pubblica"
        PRESS = "giornalistica", "Fonte giornalistica"
        REPOSITORY = "repository", "Repository ufficiale"
        SEARCH = "ricerca_mirata", "Ricerca mirata"
        ARCHIVE = "archivio", "Archivio redazionale"

    class Terms(models.TextChoices):
        VERIFIED = "verificate", "Condizioni verificate"
        CONDITIONS = "con_condizioni", "Consentito con condizioni"
        TO_CHECK = "da_verificare", "Da verificare"
        NOT_ALLOWED = "non_consentito", "Non consentito senza permesso"

    slug = models.SlugField(unique=True)
    name = models.CharField("nome", max_length=200)
    publisher = models.CharField("editore", max_length=200)
    origin_group = models.CharField(
        "gruppo di origine", max_length=120, help_text="Per evitare che lo stesso gruppo occupi la selezione"
    )
    kind = models.CharField("tipo", max_length=32, choices=Kind.choices)
    role = models.CharField("ruolo", max_length=32, choices=Role.choices)
    url = models.URLField("URL autorizzato", max_length=600, blank=True)
    homepage = models.URLField(max_length=600, blank=True)
    extra_allowed_hosts = models.CharField(
        "altri host consentiti",
        max_length=400,
        blank=True,
        help_text="Separati da virgola (per redirect noti)",
    )
    language = models.CharField("lingua", max_length=8, default="en")
    status = models.CharField("stato", max_length=16, choices=Status.choices, default=Status.CANDIDATE)
    terms_status = models.CharField(
        "condizioni d'uso", max_length=20, choices=Terms.choices, default=Terms.TO_CHECK
    )
    terms_url = models.URLField("pagina delle condizioni", max_length=600, blank=True)
    terms_notes = models.TextField("regole d'uso e attribuzione", blank=True)
    terms_checked_on = models.DateField("condizioni controllate il", null=True, blank=True)
    license = models.CharField("licenza", max_length=120, blank=True)
    cadence_minutes = models.PositiveIntegerField("cadenza (minuti)", default=360)
    priority = models.PositiveSmallIntegerField("priorità", default=2, help_text="1 alta, 3 bassa")
    min_request_interval_s = models.FloatField(
        "intervallo minimo fra richieste allo stesso host (s)", default=1.0
    )
    max_bytes = models.PositiveIntegerField("dimensione massima (byte)", default=8 * 1024 * 1024)
    default_format = models.CharField("formato predefinito", max_length=32, blank=True)
    default_topics = models.ManyToManyField("newsroom.Topic", blank=True, related_name="+")
    relevance_keywords = models.TextField(
        "parole chiave di pertinenza",
        blank=True,
        help_text="Una per riga. Se presenti, solo gli elementi che ne contengono almeno una diventano candidati.",
    )
    max_candidates_per_run = models.PositiveSmallIntegerField("massimo candidati per raccolta", default=8)
    excerpt_chars = models.PositiveIntegerField(
        "lunghezza massima dell'estratto",
        default=0,
        help_text="0 = predefinita (4000 caratteri). Più bassa quando le condizioni vietano di conservare porzioni "
        "significative del contenuto: si tengono titolo, link e un estratto breve.",
    )
    backfill_pages = models.PositiveSmallIntegerField("pagine di recupero storico", default=3)
    auto_publish = models.BooleanField(
        "pubblicazione automatica dei fatti semplici",
        default=False,
        help_text="Attiva solo se anche l'interruttore generale lo è",
    )
    robots_exception = models.TextField(
        "eccezione documentata a robots.txt",
        blank=True,
        help_text="Solo per API ufficiali le cui condizioni autorizzano espressamente l'accesso automatico. "
        "Indica la regola e il link. Vuoto = robots.txt rispettato rigorosamente.",
    )
    notes = models.TextField("note", blank=True)

    # Stato operativo
    last_attempt_at = models.DateTimeField("ultimo tentativo", null=True, blank=True)
    last_success_at = models.DateTimeField("ultimo successo", null=True, blank=True)
    next_due_at = models.DateTimeField("prossimo controllo", null=True, blank=True)
    consecutive_failures = models.PositiveIntegerField("fallimenti consecutivi", default=0)
    failing_since = models.DateTimeField("in errore dal", null=True, blank=True)
    last_error = models.TextField("ultimo errore", blank=True)
    last_http_status = models.PositiveSmallIntegerField(null=True, blank=True)
    etag = models.CharField(max_length=400, blank=True)
    last_modified = models.CharField(max_length=100, blank=True)
    cursor = models.JSONField("cursore", default=dict, blank=True)
    last_item_count = models.PositiveIntegerField(null=True, blank=True)
    zero_streak = models.PositiveIntegerField("raccolte consecutive senza elementi", default=0)
    retry_after_until = models.DateTimeField(null=True, blank=True)
    fetch_lock_until = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "fonte"
        verbose_name_plural = "fonti"
        ordering = ["priority", "name"]

    def __str__(self) -> str:
        return self.name

    @property
    def is_automatic(self) -> bool:
        return self.status == self.Status.ACTIVE and self.kind != self.Kind.MANUAL

    def allowed_hosts(self) -> set[str]:
        hosts = set()
        if self.url:
            hosts.add((urlsplit(self.url).hostname or "").lower())
        for h in self.extra_allowed_hosts.split(","):
            if h.strip():
                hosts.add(h.strip().lower())
        hosts.discard("")
        return hosts

    def keyword_list(self) -> list[str]:
        return [k.strip().lower() for k in self.relevance_keywords.splitlines() if k.strip()]

    @property
    def health(self) -> str:
        """Stato di salute leggibile: separa il guasto tecnico dal «nessuna novità»."""
        if not self.is_automatic:
            return {
                self.Status.MANUAL: "manuale",
                self.Status.CANDIDATE: "candidata",
                self.Status.SUSPENDED: "sospesa",
            }.get(self.status, self.status)
        now = timezone.now()
        if self.last_attempt_at is None:
            return "mai controllata"
        if self.consecutive_failures >= 3:
            return "in errore"
        if self.last_success_at is None or now - self.last_success_at > timedelta(hours=24):
            return "senza successo da 24 ore"
        if self.consecutive_failures:
            return "instabile"
        if self.zero_streak >= 8:
            return "zero elementi prolungato"
        return "regolare"

    @property
    def is_healthy(self) -> bool:
        return self.health in {"regolare", "zero elementi prolungato"} or not self.is_automatic


class FetchRun(models.Model):
    """Una singola esecuzione di raccolta, con esito ed errori diagnostici."""

    class Outcome(models.TextChoices):
        RUNNING = "in_corso", "In corso"
        SUCCESS = "successo", "Successo"
        NOT_MODIFIED = "invariato", "Invariato (304)"
        EMPTY = "vuoto", "Successo senza elementi"
        ERROR = "errore", "Errore"
        SKIPPED = "saltata", "Saltata"

    source = models.ForeignKey(Source, on_delete=models.CASCADE, related_name="runs")
    trigger = models.CharField("origine", max_length=32, default="scheduler")
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    outcome = models.CharField(max_length=16, choices=Outcome.choices, default=Outcome.RUNNING)
    http_status = models.PositiveSmallIntegerField(null=True, blank=True)
    bytes_received = models.PositiveIntegerField(default=0)
    items_found = models.PositiveIntegerField(default=0)
    items_new = models.PositiveIntegerField(default=0)
    items_updated = models.PositiveIntegerField(default=0)
    candidates_created = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True)
    diagnostics = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = "esecuzione di raccolta"
        verbose_name_plural = "esecuzioni di raccolta"
        ordering = ["-started_at"]
        indexes = [models.Index(fields=["source", "-started_at"])]

    def __str__(self) -> str:
        return f"{self.source.slug} {self.started_at:%Y-%m-%d %H:%M} {self.outcome}"

    @property
    def is_success(self) -> bool:
        return self.outcome in {self.Outcome.SUCCESS, self.Outcome.NOT_MODIFIED, self.Outcome.EMPTY}


class HostThrottle(models.Model):
    """Distanzia le richieste allo stesso host anche fra worker diversi (es. 3 s per arXiv)."""

    host = models.CharField(max_length=255, primary_key=True)
    next_allowed_at = models.DateTimeField()

    def __str__(self) -> str:
        return self.host


class RobotsCache(models.Model):
    host = models.CharField(max_length=255, primary_key=True)
    fetched_at = models.DateTimeField()
    status = models.PositiveSmallIntegerField()
    body = models.TextField(blank=True)

    def __str__(self) -> str:
        return f"{self.host} ({self.status})"


class Signal(models.Model):
    """Una misura di risonanza esterna o interna, nel tempo. Non dice se un fatto è vero: dice quanto circola."""

    class Kind(models.TextChoices):
        HN = "hn", "Hacker News (punti e commenti)"
        HF = "hf", "Hugging Face Daily Papers (voti)"
        GITHUB = "github", "GitHub (stelle)"

    document = models.ForeignKey("Document", on_delete=models.CASCADE, related_name="signals")
    # La versione del documento su cui è stato fatto l'abbinamento: le versioni non cambiano, quindi il giudizio
    # retrospettivo resta possibile anche se la fonte cambia link o testo dopo la misura.
    document_version = models.ForeignKey(
        "DocumentVersion",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="signals",
        verbose_name="versione misurata",
    )
    kind = models.CharField(max_length=12, choices=Kind.choices)
    # Testo senza limite: un indirizzo lungo non deve interrompere il giro né collidere per troncamento.
    key = models.TextField("oggetto misurato")
    value = models.FloatField("valore principale")
    details = models.JSONField(default=dict, blank=True)
    url = models.URLField("dove si vede", max_length=600, blank=True)
    measured_at = models.DateTimeField(default=timezone.now)
    valid = models.BooleanField("misura valida", default=True)
    invalid_reason = models.CharField("perché non è valida", max_length=300, blank=True)

    class Meta:
        verbose_name = "segnale di risonanza"
        verbose_name_plural = "segnali di risonanza"
        indexes = [models.Index(fields=["document", "kind", "-measured_at"])]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} {self.value:g} · {self.key}"


class Document(models.Model):
    """Un documento pubblicato da una fonte. Le versioni non si sovrascrivono."""

    class Triage(models.TextChoices):
        NEW = "raccolto", "Raccolto"
        CANDIDATE = "candidato", "Collegato a una storia"
        EXCLUDED = "escluso", "Escluso: non pertinente"
        DEFERRED = "rinviato", "Rinviato per capacità (rientra se cambia o se c'è posto)"
        ARCHIVE = "archivio", "Archivio: anteriore alla finestra di attualità"
        AMBIGUOUS = "ambiguo", "Da valutare (raggruppamento ambiguo)"

    source = models.ForeignKey(Source, on_delete=models.PROTECT, related_name="documents")
    external_id = models.CharField("ID esterno", max_length=500)
    kind = models.CharField("tipo", max_length=32, default="post")
    title = models.CharField("titolo", max_length=600)
    canonical_url = models.URLField("URL canonico", max_length=1000, blank=True)
    url_flagged = models.BooleanField("link sospetto", default=False)
    authors = models.TextField("autori", blank=True)
    language = models.CharField(max_length=8, blank=True)
    identifiers = models.JSONField("identificativi", default=dict, blank=True)
    outbound_links = models.JSONField(default=list, blank=True)
    published_at = models.DateTimeField("prima pubblicazione della fonte", null=True, blank=True)
    source_updated_at = models.DateTimeField("ultima modifica dichiarata", null=True, blank=True)
    first_seen_at = models.DateTimeField("rilevato il", default=timezone.now)
    last_seen_at = models.DateTimeField(default=timezone.now)
    current_version = models.ForeignKey(
        "DocumentVersion", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    triage = models.CharField(max_length=16, choices=Triage.choices, default=Triage.NEW)
    triage_reason = models.TextField("motivo", blank=True)
    prescore = models.JSONField(default=dict, blank=True)
    is_backfill = models.BooleanField("da recupero storico", default=False)

    class Meta:
        verbose_name = "documento"
        verbose_name_plural = "documenti"
        constraints = [
            models.UniqueConstraint(fields=["source", "external_id"], name="documento_unico_per_fonte")
        ]
        indexes = [
            models.Index(fields=["canonical_url"]),
            models.Index(fields=["triage", "-first_seen_at"]),
        ]

    def __str__(self) -> str:
        return self.title[:120]


class DocumentVersion(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="versions")
    number = models.PositiveIntegerField("numero progressivo")
    version_label = models.CharField("versione dichiarata", max_length=40, blank=True)
    content_hash = models.CharField(max_length=64)
    loose_hash = models.CharField(
        max_length=64, help_text="Hash insensibile a spazi, maiuscole e punteggiatura"
    )
    title = models.CharField(max_length=600)
    summary = models.TextField("estratto ripulito", blank=True)
    categories = models.JSONField(default=list, blank=True)
    metadata = models.JSONField("metadati consentiti", default=dict, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    source_updated_at = models.DateTimeField(null=True, blank=True)
    fetched_at = models.DateTimeField(default=timezone.now)
    fetch_run = models.ForeignKey(FetchRun, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        verbose_name = "versione del documento"
        verbose_name_plural = "versioni dei documenti"
        ordering = ["document", "number"]
        constraints = [
            models.UniqueConstraint(fields=["document", "content_hash"], name="versione_unica_per_contenuto"),
            models.UniqueConstraint(fields=["document", "number"], name="numero_versione_unico"),
        ]

    def __str__(self) -> str:
        label = self.version_label or f"#{self.number}"
        return f"{self.document.title[:80]} ({label})"
