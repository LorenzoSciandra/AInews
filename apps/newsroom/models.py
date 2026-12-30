import uuid

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from .scoring import band_for, compute_total

# --- Vocabolari controllati (campi distinti, come richiede la sezione 2) -----------------

FORMATS = [
    ("paper", "Paper"),
    ("modello", "Modello o strumento"),
    ("release", "Release software"),
    ("benchmark", "Benchmark o valutazione"),
    ("annuncio", "Annuncio"),
    ("analisi", "Analisi giornalistica"),
    ("norma", "Norma o atto ufficiale"),
    ("dati", "Dati e statistiche"),
    ("studio", "Studio o rapporto"),
    ("progetto", "Piano o investimento"),
]

EVIDENCE_STATES = [
    ("verificabile", "Fatto verificabile alla fonte"),
    ("dichiarazione", "Dichiarazione del produttore"),
    ("preprint", "Preprint non revisionato"),
    ("revisione_paritaria", "Pubblicato con revisione paritaria"),
    ("atti", "Volume di atti di conferenza pubblicato"),
    ("misura_indipendente", "Misura indipendente"),
    ("replica", "Replica indipendente"),
    ("atto_ufficiale", "Atto ufficiale"),
    ("dato_ufficiale", "Dato statistico ufficiale"),
    ("stima", "Stima"),
    ("scenario", "Scenario"),
    ("contestato", "Contestato"),
    ("ritrattato", "Ritrattato o smentito"),
]

SECTORS = [
    ("", "Non specificato"),
    ("ricerca", "Ricerca"),
    ("istruzione", "Istruzione"),
    ("sanita", "Sanità"),
    ("pa", "Pubblica amministrazione"),
    ("industria", "Industria"),
    ("finanza", "Finanza"),
    ("servizi", "Servizi e assistenza clienti"),
    ("software", "Software e informatica"),
    ("energia", "Energia e infrastrutture"),
]

GEOS = [
    ("globale", "Globale"),
    ("it", "Italia"),
    ("ue", "Unione europea"),
    ("usa", "Stati Uniti"),
    ("uk", "Regno Unito"),
    ("cina", "Cina"),
    ("altro", "Altro"),
]

LEVELS = [("breve", "In breve"), ("capire", "Capire"), ("tecnico", "Tecnico")]


class Topic(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField("nome", max_length=120)
    description = models.TextField("descrizione", blank=True)
    keywords = models.TextField(
        "parole chiave e sinonimi", blank=True, help_text="Una per riga, italiano e inglese"
    )
    sensitive = models.BooleanField(
        "richiede revisione rafforzata", default=False, help_text="Lavoro, norme, AGI, problemi aperti…"
    )
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "tema"
        verbose_name_plural = "temi"
        ordering = ["order", "name"]

    def __str__(self) -> str:
        return self.name

    def keyword_list(self) -> list[str]:
        return [k.strip().lower() for k in self.keywords.splitlines() if k.strip()]


class Entity(models.Model):
    """Modello, ente, autore, problema, progetto o politica. La sua pagina è il dossier."""

    KINDS = [
        ("modello", "Modello o sistema"),
        ("ente", "Ente o organizzazione"),
        ("autore", "Autore"),
        ("problema", "Problema"),
        ("progetto", "Progetto"),
        ("politica", "Norma o politica"),
        ("software", "Software"),
        ("evento", "Evento o competizione"),
    ]
    slug = models.SlugField(unique=True)
    name = models.CharField("nome", max_length=200)
    kind = models.CharField("tipo", max_length=20, choices=KINDS)
    synonyms = models.TextField("sinonimi", blank=True, help_text="Uno per riga")
    description = models.TextField("descrizione", blank=True)
    url = models.URLField("sito ufficiale", max_length=600, blank=True)
    external_ids = models.JSONField(default=dict, blank=True)
    topics = models.ManyToManyField(Topic, blank=True, related_name="entities")

    class Meta:
        verbose_name = "entità (dossier)"
        verbose_name_plural = "entità (dossier)"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def names(self) -> list[str]:
        return [self.name.lower()] + [s.strip().lower() for s in self.synonyms.splitlines() if s.strip()]


class Milestone(models.Model):
    """Tappa di un dossier: distingue promesse, scadenze previste e risultati."""

    KINDS = [("promessa", "Promessa"), ("scadenza", "Scadenza prevista"), ("risultato", "Risultato")]
    STATUSES = [
        ("attesa", "In attesa"),
        ("realizzata", "Realizzata"),
        ("rinviata", "Rinviata"),
        ("mancata", "Mancata"),
        ("smentita", "Smentita"),
    ]
    entity = models.ForeignKey(Entity, on_delete=models.CASCADE, related_name="milestones")
    title = models.CharField("tappa", max_length=300)
    kind = models.CharField("tipo", max_length=12, choices=KINDS)
    status = models.CharField("esito", max_length=12, choices=STATUSES, default="attesa")
    expected_date = models.DateField("data prevista", null=True, blank=True)
    happened_on = models.DateField("data effettiva", null=True, blank=True)
    recheck_on = models.DateField("ricontrollare il", null=True, blank=True)
    source_url = models.URLField("fonte", max_length=600, blank=True)
    source_label = models.CharField(max_length=200, blank=True)
    story = models.ForeignKey(
        "Story", null=True, blank=True, on_delete=models.SET_NULL, related_name="milestones"
    )
    notes = models.TextField(blank=True)

    class Meta:
        verbose_name = "tappa"
        verbose_name_plural = "tappe"
        ordering = ["entity", models.F("happened_on").asc(nulls_last=True), "expected_date"]

    def __str__(self) -> str:
        return self.title

    @property
    def sort_date(self):
        return self.happened_on or self.expected_date


class StoryQuerySet(models.QuerySet):
    def public(self):
        """Solo storie con una revisione pubblicata: le bozze non escono mai."""
        return self.filter(
            published_revision__isnull=False,
            published_revision__state="pubblicata",
            merged_into__isnull=True,
        ).exclude(state__in=["scartata", "unita", "sospesa"])

    def current_affairs(self):
        return self.public().filter(collection=Story.Collection.CURRENT, is_backfill=False)


class Story(models.Model):
    """Una storia racconta un evento e le sue revisioni. ID e URL sono stabili."""

    class State(models.TextChoices):
        CANDIDATE = "candidato", "Candidato"
        WORKING = "in_lavorazione", "In lavorazione"
        PUBLISHED = "pubblicata", "Pubblicata"
        SUSPENDED = "sospesa", "Sospesa per verifica"
        DISCARDED = "scartata", "Scartata"
        MERGED = "unita", "Unita a un'altra storia"

    class Collection(models.TextChoices):
        CURRENT = "attualita", "Attualità"
        HISTORICAL = "storico", "Archivio storico"
        SYNTHETIC = "sintetico", "Esempio sintetico di test"

    uid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    slug = models.SlugField(max_length=120, unique=True)
    collection = models.CharField(
        "raccolta", max_length=12, choices=Collection.choices, default=Collection.CURRENT
    )
    state = models.CharField(
        "stato di lavorazione", max_length=16, choices=State.choices, default=State.CANDIDATE
    )
    working_title = models.CharField("titolo di lavoro", max_length=600)
    format = models.CharField("formato", max_length=20, choices=FORMATS, default="annuncio")
    evidence_status = models.CharField(
        "stato delle evidenze", max_length=24, choices=EVIDENCE_STATES, default="dichiarazione"
    )
    sector = models.CharField("settore", max_length=20, choices=SECTORS, blank=True)
    geo = models.CharField("area geografica", max_length=12, choices=GEOS, default="globale")
    topics = models.ManyToManyField(Topic, blank=True, related_name="stories", verbose_name="temi")
    entities = models.ManyToManyField(Entity, blank=True, related_name="stories", verbose_name="entità")
    origin_group = models.CharField("gruppo di origine", max_length=120, blank=True)
    has_code = models.BooleanField("codice disponibile", default=False)
    has_weights = models.BooleanField("pesi disponibili", default=False)
    event_date = models.DateField("data dell'evento", null=True, blank=True)

    # Punteggi spiegabili (sezione 5): 0–4 con giustificazione.
    novelty = models.PositiveSmallIntegerField("novità", default=0)
    solidity = models.PositiveSmallIntegerField("solidità", default=0)
    impact = models.PositiveSmallIntegerField("impatto", default=0)
    utility = models.PositiveSmallIntegerField("utilità", default=0)
    novelty_why = models.CharField(max_length=400, blank=True)
    solidity_why = models.CharField(max_length=400, blank=True)
    impact_why = models.CharField(max_length=400, blank=True)
    utility_why = models.CharField(max_length=400, blank=True)
    score_total = models.DecimalField(max_digits=5, decimal_places=1, default=0)
    score_auto = models.BooleanField("punteggio automatico preliminare", default=True)
    niche_exception = models.CharField("eccezione motivata per tema di nicchia", max_length=300, blank=True)
    # Risonanza (0–4): quanto la storia circola e viene ripresa. Non entra nei quattro punteggi editoriali
    # e non rende pubblicabile nulla: ordina la selezione e segnala ciò che è molto discusso ma poco verificato.
    resonance = models.PositiveSmallIntegerField("risonanza", default=0)
    resonance_why = models.CharField("perché questa risonanza", max_length=600, blank=True)
    resonance_details = models.JSONField(default=dict, blank=True)
    resonance_at = models.DateTimeField("risonanza calcolata il", null=True, blank=True)

    # Interesse per chi legge (0–4): decide posizione e durata in prima pagina, mai la pubblicazione.
    interest = models.PositiveSmallIntegerField(
        "interesse per chi legge",
        default=2,
        help_text="0 chi sviluppa · 1 chi studia · 2 curiosi · 3 interesse ampio · 4 per tutti",
    )
    interest_why = models.CharField("perché questo interesse", max_length=300, blank=True)
    interest_auto = models.BooleanField("interesse calcolato dal sistema", default=True)

    # Coda di redazione
    entered_queue_at = models.DateTimeField(default=timezone.now)
    queue_reason = models.CharField("motivo in coda", max_length=300, blank=True)
    snoozed_until = models.DateTimeField("rinviata fino al", null=True, blank=True)
    discard_reason = models.TextField(blank=True)
    suspend_reason = models.TextField(blank=True)
    needs_attention = models.BooleanField("aggiornamento da valutare", default=False)
    merged_into = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    is_backfill = models.BooleanField("da recupero storico", default=False)

    published_revision = models.ForeignKey(
        "Revision",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name="revisione pubblica corrente",
    )
    first_published_at = models.DateTimeField(null=True, blank=True)
    last_public_change_at = models.DateTimeField(
        "ultimo cambiamento pubblico rilevante", null=True, blank=True, db_index=True
    )
    search_vector = SearchVectorField(null=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = StoryQuerySet.as_manager()

    class Meta:
        verbose_name = "storia"
        verbose_name_plural = "storie"
        ordering = ["-last_public_change_at", "-created_at"]
        indexes = [
            GinIndex(fields=["search_vector"], name="storia_ricerca_gin"),
            models.Index(fields=["state", "-score_total"]),
            models.Index(fields=["collection", "-last_public_change_at"]),
        ]

    def __str__(self) -> str:
        return self.working_title[:100]

    def save(self, *args, **kwargs):
        self.score_total = compute_total(self.novelty, self.solidity, self.impact, self.utility)
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        from django.urls import reverse

        return reverse("public:story", args=[self.slug])

    @property
    def band(self) -> str:
        return band_for(self.score_total, self.solidity)

    @property
    def is_sensitive(self) -> bool:
        return self.topics.filter(sensitive=True).exists()

    @property
    def interest_label(self) -> str:
        from .interest import LABELS

        return LABELS.get(self.interest, "")

    def score_breakdown(self) -> list[dict]:
        return [
            {
                "key": "novelty",
                "label": "Novità",
                "weight": 30,
                "value": self.novelty,
                "why": self.novelty_why,
            },
            {
                "key": "solidity",
                "label": "Solidità",
                "weight": 30,
                "value": self.solidity,
                "why": self.solidity_why,
            },
            {"key": "impact", "label": "Impatto", "weight": 25, "value": self.impact, "why": self.impact_why},
            {
                "key": "utility",
                "label": "Utilità",
                "weight": 15,
                "value": self.utility,
                "why": self.utility_why,
            },
        ]

    def primary_document(self):
        link = (
            self.story_documents.filter(role="originale")
            .select_related("document")
            .order_by("added_at")
            .first()
        )
        if link is None:
            link = self.story_documents.select_related("document").order_by("added_at").first()
        return link.document if link else None


class StoryKey(models.Model):
    """Identificativi forti per il raggruppamento: arXiv senza versione, DOI, repo@tag, URL, hash."""

    key = models.CharField(max_length=500, unique=True)
    story = models.ForeignKey(Story, on_delete=models.CASCADE, related_name="keys")

    class Meta:
        verbose_name = "chiave di raggruppamento"
        verbose_name_plural = "chiavi di raggruppamento"

    def __str__(self) -> str:
        return self.key


class StoryDocument(models.Model):
    ROLES = [
        ("originale", "Origine dell'informazione"),
        ("ripresa", "Ripresa della stessa origine"),
        ("copertura", "Altra copertura"),
        ("conferma", "Conferma indipendente"),
        ("contestazione", "Contestazione"),
        ("contesto", "Contesto"),
    ]
    story = models.ForeignKey(Story, on_delete=models.CASCADE, related_name="story_documents")
    document = models.OneToOneField(
        "sources.Document",
        on_delete=models.CASCADE,
        related_name="story_link",
        help_text="Un documento appartiene a una sola storia; unione e separazione lo spostano.",
    )
    role = models.CharField("ruolo", max_length=16, choices=ROLES, default="originale")
    derives_from = models.ForeignKey(
        "sources.Document",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="derived_links",
        verbose_name="deriva da",
    )
    added_at = models.DateTimeField(default=timezone.now)
    note = models.CharField(max_length=300, blank=True)

    class Meta:
        verbose_name = "documento della storia"
        verbose_name_plural = "documenti della storia"
        ordering = ["added_at"]

    def __str__(self) -> str:
        return f"{self.story_id} ← documento {self.document_id} ({self.role})"


class ClusterSuggestion(models.Model):
    """Possibile stesso evento: la redazione decide se unire o tenere separato."""

    story = models.ForeignKey(Story, on_delete=models.CASCADE, related_name="cluster_suggestions")
    other = models.ForeignKey(Story, on_delete=models.CASCADE, related_name="+")
    similarity = models.FloatField()
    reason = models.CharField(max_length=300)
    status = models.CharField(
        max_length=12,
        default="aperta",
        choices=[("aperta", "Aperta"), ("unite", "Unite"), ("separate", "Separate")],
    )
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["story", "other"], name="suggerimento_unico")]

    def __str__(self) -> str:
        return f"{self.story_id} ~ {self.other_id} ({self.similarity})"


# Firme delle schede uscite senza una persona: modello di testo fisso oppure redazione automatica.
AGENTS_MARKER = "redazione automatica"
AUTOMATIC = {"bollettino automatico", AGENTS_MARKER}


class Revision(models.Model):
    """Revisione numerata. Una volta approvata è immutabile."""

    class State(models.TextChoices):
        DRAFT = "bozza", "Bozza"
        REVIEW = "in_revisione", "In revisione"
        APPROVED = "approvata", "Approvata"
        PUBLISHED = "pubblicata", "Pubblicata"
        SUPERSEDED = "superata", "Superata"
        DISCARDED = "scartata", "Scartata"

    class Kind(models.TextChoices):
        INITIAL = "iniziale", "Prima pubblicazione"
        SUBSTANTIAL = "sostanziale", "Aggiornamento sostanziale"
        MINOR = "minore", "Modifica minore"
        CORRECTION = "rettifica", "Rettifica"

    IMMUTABLE_STATES = {State.APPROVED, State.PUBLISHED, State.SUPERSEDED}
    CONTENT_FIELDS = [
        "title",
        "short_title",
        "dek",
        "what_changed",
        "why_it_matters",
        "uncertain",
        "in_breve",
        "capire",
        "tecnico",
        "next_step_text",
        "next_step_url",
        "change_summary",
        "correction_note",
        "chart_key",
        "explainer",
        "reader_question",
        "short_answer",
        "main_limit",
        "kind",
        "importance",
        "event_date",
        "meta",
    ]

    story = models.ForeignKey(Story, on_delete=models.CASCADE, related_name="revisions")
    number = models.PositiveIntegerField("numero")
    state = models.CharField(max_length=16, choices=State.choices, default=State.DRAFT)
    kind = models.CharField("tipo", max_length=16, choices=Kind.choices, default=Kind.INITIAL)
    previous = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    title = models.CharField("titolo", max_length=300)
    short_title = models.CharField(
        "titolo breve",
        max_length=90,
        blank=True,
        help_text="Facoltativo: per la copertina di Oggi, al massimo 90 caratteri. Se vuoto si usa il titolo.",
    )
    dek = models.CharField("sommario", max_length=400, blank=True)
    what_changed = models.TextField("cosa è cambiato", blank=True)
    why_it_matters = models.TextField("perché conta", blank=True)
    uncertain = models.TextField("cosa resta incerto", blank=True)
    in_breve = models.TextField(
        "In breve", blank=True, help_text="Circa 50–90 parole: un fatto, una conseguenza, una cautela"
    )
    capire = models.TextField("Capire", blank=True, help_text="Paragrafi separati da una riga vuota")
    tecnico = models.TextField("Tecnico", blank=True)
    next_step_text = models.CharField("passo successivo", max_length=300, blank=True)
    next_step_url = models.URLField("link del passo successivo", max_length=600, blank=True)
    change_summary = models.CharField(
        "cosa cambia rispetto a prima",
        max_length=400,
        blank=True,
        help_text="Obbligatorio per aggiornamenti e rettifiche",
    )
    correction_note = models.TextField("cosa era errato", blank=True)
    chart_key = models.CharField("grafica", max_length=60, blank=True)
    explainer = models.TextField(
        "spiegazione visiva",
        blank=True,
        help_text="Facoltativa: una figura a passi specifica della notizia (benchmark, prova o meccanismo). "
        "Ogni numero deve comparire nelle affermazioni.",
    )
    reader_question = models.CharField(
        "domanda del lettore",
        max_length=200,
        blank=True,
        help_text="Facoltativa. La domanda concreta a cui la storia risponde nella lettura rapida di «Oggi». "
        "Es.: «Quante delle otto prove sono state verificate con Lean?»",
    )
    short_answer = models.CharField(
        "risposta più breve corretta",
        max_length=400,
        blank=True,
        help_text="Facoltativa. Una o due frasi, con gli stessi numeri e limiti del resto. Vuota: si usa il sommario.",
    )
    main_limit = models.CharField(
        "limite principale",
        max_length=300,
        blank=True,
        help_text="Facoltativo. Il dubbio più importante, in una frase. Vuoto: la prima frase di «Cosa resta incerto».",
    )
    importance = models.CharField(
        "collocazione",
        max_length=12,
        default="tematico",
        choices=[("evidenza", "In evidenza"), ("tematico", "Flusso tematico"), ("archivio", "Solo archivio")],
    )
    event_date = models.DateField("data dell'evento", null=True, blank=True)
    score_snapshot = models.JSONField(default=dict, blank=True)
    meta = models.JSONField(
        "metadati proposti",
        default=dict,
        blank=True,
        help_text="Formato, evidenze, temi, entità, codice, pesi e data proposti con questa revisione: "
        "diventano pubblici solo con l'approvazione.",
    )
    generated_by = models.CharField("preparata da", max_length=120, default="redazione")
    sensitive_checked = models.BooleanField("affermazioni sensibili verificate", default=False)
    announce = models.BooleanField("segnalare ai lettori", default=True)

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        verbose_name = "revisione"
        verbose_name_plural = "revisioni"
        ordering = ["story", "number"]
        constraints = [models.UniqueConstraint(fields=["story", "number"], name="revisione_numerata_unica")]

    def __str__(self) -> str:
        return f"{self.story.slug} r{self.number} ({self.state})"

    def save(self, *args, **kwargs):
        if self.pk:
            old = Revision.objects.filter(pk=self.pk).values(*self.CONTENT_FIELDS, "state").first()
            if old and old["state"] in self.IMMUTABLE_STATES:
                changed = [f for f in self.CONTENT_FIELDS if old[f] != getattr(self, f)]
                if changed:
                    raise ValidationError(
                        f"La revisione {self.number} è {old['state']}: il contenuto è immutabile ({', '.join(changed)}). "
                        "Crea una nuova revisione."
                    )
        super().save(*args, **kwargs)

    @property
    def is_editable(self) -> bool:
        return self.state in {self.State.DRAFT, self.State.REVIEW}

    @property
    def is_public_event(self) -> bool:
        return self.kind in {self.Kind.INITIAL, self.Kind.SUBSTANTIAL, self.Kind.CORRECTION}

    def capire_paragraphs(self) -> list[str]:
        return [p.strip() for p in self.capire.split("\n\n") if p.strip()]

    def tecnico_paragraphs(self) -> list[str]:
        return [p.strip() for p in self.tecnico.split("\n\n") if p.strip()]

    @property
    def automatic(self):
        """Uscita senza l'approvazione di una persona. Una bozza degli agenti approvata a mano non lo è."""
        return self.generated_by in AUTOMATIC and self.reviewer_id is None

    @property
    def brief_repeats_cards(self) -> bool:
        """«In breve» uguale alle tre schede già in pagina: mostrarlo farebbe leggere due volte lo stesso testo."""
        cards = " ".join([self.what_changed, self.why_it_matters, self.uncertain])
        return " ".join(self.in_breve.split()) == " ".join(cards.split())

    def word_count_breve(self) -> int:
        return len(self.in_breve.split())


class Claim(models.Model):
    """Affermazione di una revisione, tracciata fino al punto preciso dei documenti."""

    KINDS = [
        ("fatto", "Fatto verificabile"),
        ("dichiarazione", "Dichiarazione"),
        ("misura_indipendente", "Misura indipendente"),
        ("stima", "Stima"),
        ("scenario", "Scenario"),
        ("interpretazione", "Interpretazione della redazione"),
    ]
    revision = models.ForeignKey(Revision, on_delete=models.CASCADE, related_name="claims")
    order = models.PositiveSmallIntegerField(default=0)
    text = models.TextField("affermazione")
    kind = models.CharField("natura", max_length=24, choices=KINDS, default="fatto")
    subject = models.CharField("soggetto", max_length=200, blank=True)
    value = models.CharField("valore", max_length=80, blank=True)
    unit = models.CharField("unità", max_length=60, blank=True)
    protocol = models.CharField("protocollo o contesto", max_length=400, blank=True)
    chart_data = models.BooleanField("usata in una grafica", default=False)

    class Meta:
        verbose_name = "affermazione"
        verbose_name_plural = "affermazioni"
        ordering = ["revision", "order", "id"]

    def __str__(self) -> str:
        return self.text[:100]


class Evidence(models.Model):
    ROLES = [
        ("primaria", "Fonte primaria"),
        ("conferma", "Conferma indipendente"),
        ("ripresa", "Ripresa"),
        ("contestazione", "Contestazione"),
        ("contesto", "Contesto"),
    ]
    STANCES = [("supporta", "Supporta"), ("contesta", "Contesta"), ("chiarisce", "Chiarisce")]
    claim = models.ForeignKey(Claim, on_delete=models.CASCADE, related_name="evidence")
    document_version = models.ForeignKey(
        "sources.DocumentVersion",
        on_delete=models.PROTECT,
        related_name="evidence",
        verbose_name="versione del documento",
    )
    locator = models.CharField(
        "punto preciso", max_length=200, blank=True, help_text="Sezione, pagina, tabella o paragrafo"
    )
    role = models.CharField("ruolo della fonte", max_length=16, choices=ROLES, default="primaria")
    stance = models.CharField("posizione", max_length=12, choices=STANCES, default="supporta")

    class Meta:
        verbose_name = "evidenza"
        verbose_name_plural = "evidenze"

    def __str__(self) -> str:
        return f"evidenza {self.pk}: versione {self.document_version_id}, {self.locator}"


class UpdateSignal(models.Model):
    """Qualcosa è cambiato in un documento collegato: va valutato dalla redazione."""

    KINDS = [
        ("nuova_versione", "Nuova versione del documento"),
        ("modifica_minore", "Modifica minore"),
        ("nuovo_documento", "Nuovo documento collegato"),
        ("link_codice", "Compare un link al codice"),
        ("rettifica_originale", "L'originale scientifico ha una rettifica o una revoca"),
        ("citazione_scomparsa", "La fonte non cita più l'originale confermato"),
    ]
    story = models.ForeignKey(Story, on_delete=models.CASCADE, related_name="signals")
    document_version = models.ForeignKey(
        "sources.DocumentVersion", null=True, blank=True, on_delete=models.CASCADE
    )
    kind = models.CharField(max_length=20, choices=KINDS)
    detail = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution = models.CharField(max_length=40, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )

    class Meta:
        verbose_name = "segnale di aggiornamento"
        verbose_name_plural = "segnali di aggiornamento"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["story", "document_version", "kind"], name="segnale_unico_per_versione"
            )
        ]

    def __str__(self) -> str:
        return f"{self.kind}: {self.detail[:60]}"


class PublicationEvent(models.Model):
    """Creato nella stessa transazione della pubblicazione, elaborato dopo il commit."""

    CHANNELS = [("sito", "Pagine del sito"), ("rss", "Feed RSS"), ("indice", "Indice di ricerca")]
    revision = models.ForeignKey(Revision, on_delete=models.CASCADE, related_name="publication_events")
    channel = models.CharField(max_length=16, choices=CHANNELS)
    recipient = models.CharField(max_length=120, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)
    processed_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    error = models.TextField(blank=True)

    class Meta:
        verbose_name = "evento di pubblicazione"
        verbose_name_plural = "eventi di pubblicazione"
        constraints = [
            models.UniqueConstraint(
                fields=["revision", "channel", "recipient"], name="evento_unico_per_canale"
            )
        ]

    def __str__(self) -> str:
        return f"{self.channel} r{self.revision_id}"


class ChangeLog(models.Model):
    """Registro delle modifiche: correzioni, fusioni, cambi di stato, con operatore e motivo."""

    at = models.DateTimeField(default=timezone.now, db_index=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=40)
    story = models.ForeignKey(Story, null=True, blank=True, on_delete=models.CASCADE, related_name="log")
    revision = models.ForeignKey(Revision, null=True, blank=True, on_delete=models.SET_NULL)
    reason = models.TextField(blank=True)
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = "registro modifiche"
        verbose_name_plural = "registro modifiche"
        ordering = ["-at"]

    def __str__(self) -> str:
        return f"{self.at:%Y-%m-%d %H:%M} {self.action}"


class ShortlistEntry(models.Model):
    """Storia proposta al curatore nella selezione del giorno. Serve a misurare la selezione."""

    day = models.DateField("giorno", db_index=True)
    story = models.ForeignKey(Story, on_delete=models.CASCADE, related_name="shortlist_entries")
    rank = models.PositiveSmallIntegerField("posizione")
    kind = models.CharField("tipo", max_length=20, default="nuova")  # nuova | aggiornamento
    score = models.DecimalField(max_digits=5, decimal_places=1, default=0)
    reason = models.CharField("motivo", max_length=300, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "voce della selezione del giorno"
        verbose_name_plural = "selezione del giorno"
        ordering = ["-day", "rank"]
        constraints = [models.UniqueConstraint(fields=["day", "story"], name="una_voce_per_storia_al_giorno")]

    def __str__(self) -> str:
        return f"{self.day} #{self.rank} {self.story_id}"


class SelectionAudit(models.Model):
    """Giudizio del curatore su un documento rinviato o escluso, preso dal campione quotidiano."""

    class Verdict(models.TextChoices):
        DESERVED = "meritava", "Meritava la pubblicazione"
        RIGHT = "giusto", "Giusto lasciarlo fuori"
        UNSURE = "incerto", "Non so"

    document = models.ForeignKey("sources.Document", on_delete=models.CASCADE, related_name="audits")
    triage = models.CharField("stato al momento del giudizio", max_length=20)
    triage_reason = models.TextField("motivo dell'esclusione", blank=True)
    prescore_total = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    verdict = models.CharField("giudizio", max_length=20, choices=Verdict.choices)
    note = models.CharField("nota", max_length=400, blank=True)
    readmitted = models.BooleanField("riammesso", default=False)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        verbose_name = "giudizio sulla selezione"
        verbose_name_plural = "giudizi sulla selezione"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.document_id} {self.triage} → {self.verdict}"


class OriginalLink(models.Model):
    """Proposta di collegamento all'originale scientifico (DOI o arXiv) trovata nei documenti di una storia.

    È una proposta: la conferma è del curatore e non cambia da sola solidità, livello di evidenza o pubblicazione.
    Si salvano solo metadati bibliografici (titolo, autori, sede, date, tipo, versione, rettifiche), mai l'abstract.
    """

    class Status(models.TextChoices):
        PROPOSED = "proposta", "Proposta da verificare"
        CONFIRMED = "confermata", "Confermata dal curatore"
        REJECTED = "respinta", "Respinta dal curatore"
        NOT_FOUND = "non_trovata", "Identificativo non trovato nel registro"
        ERROR = "errore", "Registro non raggiungibile: da ritentare"

    story = models.ForeignKey(Story, on_delete=models.CASCADE, related_name="original_links")
    identifier = models.CharField("identificativo", max_length=300, help_text="doi:… oppure arxiv:…")
    found_in = models.JSONField("trovato in", default=list, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PROPOSED)
    record = models.JSONField("metadati bibliografici", default=dict, blank=True)
    registry = models.CharField("registro", max_length=40, blank=True)
    fetched_at = models.DateTimeField("letto il", null=True, blank=True)
    conflicts = models.JSONField("da controllare", default=list, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "collegamento all'originale"
        verbose_name_plural = "collegamenti agli originali"
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(fields=["story", "identifier"], name="originale_unico_per_storia")
        ]

    def __str__(self) -> str:
        return f"{self.story_id} → {self.identifier} ({self.status})"


class BlindJudgment(models.Model):
    """Giudizio alla cieca: il curatore vede titolo ed estratto. Fonte e gruppo compaiono dopo il voto.

    Serve a misurare la selezione (Precision@8, casi meritevoli fuori selezione). Non cambia nulla nel flusso:
    per riammettere un documento si usa il campione della pagina «Selezione».
    """

    class Verdict(models.TextChoices):
        YES = "merita", "Merita spazio oggi"
        NO = "non_merita", "Non merita spazio"
        UNSURE = "incerto", "Non so"

    day = models.DateField("giorno della valutazione", db_index=True)
    item = models.CharField("elemento", max_length=40, help_text="storia:N oppure documento:N")
    story = models.ForeignKey(Story, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    document = models.ForeignKey(
        "sources.Document", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    groups = models.JSONField(
        "gruppi", default=list, help_text="Da dove viene: selezione con/senza risonanza, sospesa, rinviato…"
    )
    source = models.CharField("fonte", max_length=80, blank=True)
    first_published_at = models.DateTimeField(null=True, blank=True)
    first_seen_at = models.DateTimeField(null=True, blank=True)
    verdict = models.CharField("giudizio", max_length=12, choices=Verdict.choices)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "giudizio alla cieca"
        verbose_name_plural = "giudizi alla cieca"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["day", "item", "reviewer"], name="un_giudizio_cieco_al_giorno")
        ]

    def __str__(self) -> str:
        return f"{self.day} {self.item} → {self.verdict}"


class BlindSample(models.Model):
    """L'elenco della valutazione alla cieca di una giornata, congelato alla prima apertura.

    È lo stesso per tutti i revisori e tutte le sessioni: un'acquisizione a metà giornata non sposta il campione e
    due revisori giudicano gli stessi elementi, nelle stesse configurazioni.
    """

    day = models.DateField("giorno", unique=True)
    items = models.JSONField("elementi", default=list)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "campione della valutazione alla cieca"
        verbose_name_plural = "campioni della valutazione alla cieca"
        ordering = ["-day"]

    def __str__(self) -> str:
        return f"{self.day}: {len(self.items)} elementi"


class EditionDay(models.Model):
    """Lo stato dell'edizione di un giorno (Europe/Rome): aperta finché una persona non la chiude.

    Serve a dire ai lettori, senza titoli né dettagli, se la giornata è ancora in revisione o è stata decisa,
    anche con zero pubblicazioni.
    """

    day = models.DateField("giorno", unique=True)
    closed_at = models.DateTimeField("chiusa il", null=True, blank=True)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "edizione del giorno"
        verbose_name_plural = "edizioni del giorno"
        ordering = ["-day"]

    def __str__(self) -> str:
        return f"{self.day}: {'chiusa' if self.closed_at else 'aperta'}"


class Question(models.Model):
    """Dossier costruito intorno a una domanda dei lettori, con una risposta corrente versionata.

    La risposta cambia solo con una nuova versione approvata; le versioni precedenti restano consultabili. Ogni
    versione poggia su affermazioni di revisioni pubblicate. Una nuova fonte o una rettifica su una storia collegata
    mette il dossier in revisione (`QuestionReview`), senza cambiare la risposta da sola.
    """

    slug = models.SlugField(unique=True, max_length=120)
    question = models.CharField("domanda", max_length=200)
    topics = models.ManyToManyField(Topic, blank=True, related_name="questions", verbose_name="temi")
    stories = models.ManyToManyField(
        Story, blank=True, related_name="questions", verbose_name="storie collegate"
    )
    milestones = models.ManyToManyField(
        Milestone, blank=True, related_name="questions", verbose_name="tappe e scadenze"
    )
    learning_path = models.ForeignKey(
        "library.LearningPath",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="questions",
        verbose_name="percorso per approfondire",
    )
    learn_label = models.CharField(
        "domanda per imparare",
        max_length=120,
        blank=True,
        help_text="Il link al percorso, scritto come domanda. Es.: «Come funziona una verifica formale?»",
    )
    published_version = models.ForeignKey(
        "QuestionVersion", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    needs_review = models.BooleanField("da rivedere", default=False)
    order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "domanda (dossier)"
        verbose_name_plural = "domande (dossier)"
        ordering = ["order", "question"]

    def __str__(self) -> str:
        return self.question

    def get_absolute_url(self) -> str:
        from django.urls import reverse

        return reverse("public:question", args=[self.slug])


class QuestionVersion(models.Model):
    class State(models.TextChoices):
        DRAFT = "bozza", "Bozza"
        PUBLISHED = "pubblicata", "Pubblicata"
        SUPERSEDED = "superata", "Superata"

    CONTENT_FIELDS = [
        "answer",
        "main_doubt",
        "before",
        "now_known",
        "change_note",
        "minor",
        "trigger_revision_id",
        "verified_on",
        "next_check",
        "next_check_on",
    ]
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="versions")
    number = models.PositiveIntegerField("numero")
    state = models.CharField(max_length=12, choices=State.choices, default=State.DRAFT)
    answer = models.TextField(
        "risposta attuale", help_text="La migliore risposta disponibile oggi, in poche frasi."
    )
    main_doubt = models.CharField("dubbio principale", max_length=400)
    before = models.TextField(
        "prima pensavamo",
        blank=True,
        help_text="Vuoto nella prima versione: si legge «nessuna risposta pubblicata».",
    )
    now_known = models.TextField("ora sappiamo")
    change_note = models.CharField("che cosa ha cambiato la risposta", max_length=400, blank=True)
    minor = models.BooleanField(
        "modifica minore",
        default=False,
        help_text="Correzione di forma: la risposta non cambia nella sostanza.",
    )
    trigger_revision = models.ForeignKey(
        Revision,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="question_versions",
        verbose_name="la notizia che l'ha cambiata",
    )
    claims = models.ManyToManyField(Claim, through="QuestionEvidence", related_name="question_versions")
    verified_on = models.DateField("ultima verifica delle fonti")
    next_check = models.CharField("prossimo controllo", max_length=300, blank=True)
    next_check_on = models.DateField("da ricontrollare il", null=True, blank=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(default=timezone.now)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "versione della risposta"
        verbose_name_plural = "versioni della risposta"
        ordering = ["question", "number"]
        constraints = [
            models.UniqueConstraint(fields=["question", "number"], name="versione_della_domanda_unica")
        ]

    def __str__(self) -> str:
        return f"{self.question.slug} v{self.number} ({self.state})"

    def save(self, *args, **kwargs):
        if self.pk:
            old = QuestionVersion.objects.filter(pk=self.pk).values(*self.CONTENT_FIELDS, "state").first()
            if old and old["state"] != self.State.DRAFT:
                changed = [f for f in self.CONTENT_FIELDS if old[f] != getattr(self, f)]
                if changed:
                    raise ValidationError(
                        f"La versione {self.number} è {old['state']}: il contenuto è immutabile ({', '.join(changed)})."
                    )
        super().save(*args, **kwargs)


class QuestionEvidence(models.Model):
    ROLES = [
        ("prova", "Su che cosa si basa"),
        ("limite", "Limite o dubbio"),
        ("contesta", "Contesta la risposta precedente"),
    ]
    version = models.ForeignKey(QuestionVersion, on_delete=models.CASCADE, related_name="evidence")
    claim = models.ForeignKey(Claim, on_delete=models.PROTECT, related_name="+")
    role = models.CharField("ruolo", max_length=10, choices=ROLES, default="prova")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "pk"]
        constraints = [models.UniqueConstraint(fields=["version", "claim"], name="prova_unica_per_versione")]

    def __str__(self) -> str:
        return f"{self.version}: {self.get_role_display()}"


class QuestionReview(models.Model):
    """Una novità su una storia collegata: il dossier va riletto. Non cambia la risposta da sola."""

    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="reviews")
    story = models.ForeignKey(Story, on_delete=models.CASCADE, related_name="+")
    revision = models.ForeignKey(Revision, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    document = models.ForeignKey(
        "sources.Document", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reason = models.CharField("motivo", max_length=300)
    created_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    resolution = models.CharField("esito", max_length=300, blank=True)

    class Meta:
        verbose_name = "revisione del dossier da fare"
        verbose_name_plural = "revisioni dei dossier da fare"
        ordering = ["resolved_at", "-created_at"]

    def __str__(self) -> str:
        return f"{self.question.slug}: {self.reason}"


class Automation(models.Model):
    """Un'unica pianificazione, condivisa da web, scheduler e worker."""

    paused = models.BooleanField(default=False)
    hours = models.PositiveSmallIntegerField(null=True, blank=True)
    last_run = models.DateTimeField(null=True, blank=True)
    report = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return "Programma di pubblicazione"

    @property
    def interval(self):
        return self.hours or settings.AINEWS["AUTO_PUBLISH_HOURS"]

    @property
    def enabled(self):
        return settings.AINEWS["AUTO_PUBLISH_ENABLED"] and not self.paused

    @property
    def next_due(self):
        from datetime import timedelta

        return self.last_run + timedelta(hours=self.interval) if self.last_run else None


class AgentRun(models.Model):
    """Un passaggio della redazione automatica: chi ha lavorato, su che cosa, con quale esito."""

    class Agent(models.TextChoices):
        SCOUT = "cercatore", "Cercatore"
        CONFIRM = "riscontri", "Riscontri"
        WRITER = "redattore", "Redattore"
        CRITIC = "critico", "Critico"
        FIGURE = "figure", "Figure"
        DESK = "decisione", "Decisione"

    class Outcome(models.TextChoices):
        OK = "ok", "Riuscito"
        STOP = "fermato", "Fermato"
        ERROR = "errore", "Errore"

    cycle = models.UUIDField("giro", db_index=True)
    story = models.ForeignKey(
        Story, null=True, blank=True, on_delete=models.SET_NULL, related_name="agent_runs"
    )
    revision = models.ForeignKey(
        Revision, null=True, blank=True, on_delete=models.SET_NULL, related_name="agent_runs"
    )
    agent = models.CharField("agente", max_length=12, choices=Agent.choices)
    outcome = models.CharField("esito", max_length=8, choices=Outcome.choices, default=Outcome.OK)
    engine = models.CharField("motore", max_length=80, blank=True)
    summary = models.CharField("in una riga", max_length=400, blank=True)
    details = models.JSONField("dettagli", default=dict, blank=True)
    seconds = models.FloatField("secondi", default=0)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        verbose_name = "passaggio della redazione automatica"
        verbose_name_plural = "passaggi della redazione automatica"
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return f"{self.get_agent_display()} · {self.summary[:80]}"
