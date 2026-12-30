from django.db import models


class Resource(models.Model):
    """Risorsa formativa persistente: non scade dopo il giorno di pubblicazione."""

    KINDS = [
        ("corso", "Corso"),
        ("lezioni", "Lezioni o video"),
        ("libro_divulgativo", "Libro divulgativo"),
        ("libro_tecnico", "Libro tecnico"),
        ("gioco", "Esercizi interattivi"),
        ("documentazione", "Guida o documentazione"),
        ("articoli", "Articoli illustrati"),
        ("esercizio", "Esercizio guidato"),
        ("studio", "Studio o rapporto"),
    ]
    LEVELS = [("base", "Base"), ("intermedio", "Intermedio"), ("avanzato", "Avanzato")]
    COSTS = [
        ("gratuito", "Gratuito"),
        ("misto", "Gratuito con parti a pagamento"),
        ("pagamento", "A pagamento"),
    ]
    ACCESS = [
        ("testo_libero", "Contenuto completo accessibile"),
        ("scheda", "Scheda bibliografica (il testo non è online)"),
        ("iscrizione", "Accesso con iscrizione gratuita"),
        ("acquisto", "Accesso con acquisto"),
    ]

    slug = models.SlugField(unique=True)
    title = models.CharField("titolo", max_length=300)
    kind = models.CharField("tipologia", max_length=24, choices=KINDS)
    author = models.CharField("autore o ente", max_length=300)
    url = models.URLField(max_length=600)
    language = models.CharField("lingua", max_length=8, default="en")
    level = models.CharField("difficoltà", max_length=12, choices=LEVELS)
    cost = models.CharField("costo", max_length=12, choices=COSTS, default="gratuito")
    access = models.CharField("accesso", max_length=16, choices=ACCESS, default="testo_libero")
    duration_hours = models.DecimalField(
        "durata indicativa (ore)", max_digits=5, decimal_places=1, null=True, blank=True
    )
    duration_note = models.CharField("nota sulla durata", max_length=120, blank=True)
    prerequisites = models.CharField("prerequisiti", max_length=300, blank=True)
    outcome = models.CharField("cosa saprai fare alla fine", max_length=400)
    review = models.TextField("recensione ragionata", blank=True)
    review_level = models.CharField(
        "livello della recensione",
        max_length=12,
        choices=[("breve", "In breve"), ("capire", "Capire"), ("tecnico", "Tecnico")],
        default="breve",
        help_text="Distinto dalla difficoltà della risorsa",
    )
    topics = models.ManyToManyField(
        "newsroom.Topic", blank=True, related_name="resources", verbose_name="temi"
    )
    stories = models.ManyToManyField(
        "newsroom.Story", blank=True, related_name="resources", verbose_name="storie collegate"
    )
    last_checked_at = models.DateTimeField("ultima verifica del link", null=True, blank=True)
    last_check_status = models.CharField(max_length=60, blank=True)
    is_published = models.BooleanField("visibile", default=True)

    class Meta:
        verbose_name = "risorsa"
        verbose_name_plural = "risorse"
        ordering = ["level", "title"]

    def __str__(self) -> str:
        return self.title

    @property
    def is_link_ok(self) -> bool:
        return self.last_check_status.startswith("ok")


class LearningPath(models.Model):
    slug = models.SlugField(unique=True)
    title = models.CharField("titolo", max_length=200)
    goal = models.CharField("obiettivo concreto", max_length=400)
    audience = models.CharField("per chi", max_length=300)
    intro = models.TextField(blank=True)
    topics = models.ManyToManyField("newsroom.Topic", blank=True, related_name="paths")

    class Meta:
        verbose_name = "percorso"
        verbose_name_plural = "percorsi"
        ordering = ["title"]

    def __str__(self) -> str:
        return self.title


class PathStep(models.Model):
    path = models.ForeignKey(LearningPath, on_delete=models.CASCADE, related_name="steps")
    order = models.PositiveSmallIntegerField()
    resource = models.ForeignKey(Resource, on_delete=models.PROTECT, related_name="path_steps")
    note = models.CharField("cosa fare in questo passo", max_length=400)

    class Meta:
        ordering = ["path", "order"]
        constraints = [models.UniqueConstraint(fields=["path", "order"], name="passo_unico")]

    def __str__(self) -> str:
        return f"{self.path_id}·{self.order}"
