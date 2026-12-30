from django.db import models


class Job(models.Model):
    """Attività persistente in coda PostgreSQL.

    La prenotazione avviene in una transazione breve con SELECT ... FOR UPDATE SKIP LOCKED;
    le chiamate esterne si eseguono fuori dalla transazione. La chiave di idempotenza impedisce
    di accodare due volte lo stesso lavoro.
    """

    class State(models.TextChoices):
        QUEUED = "in_coda", "In coda"
        RUNNING = "in_esecuzione", "In esecuzione"
        DONE = "completata", "Completata"
        FAILED = "da_riprovare", "Da riprovare"
        DEAD = "isolata", "Isolata dopo troppi errori"

    kind = models.CharField("tipo", max_length=64)
    payload = models.JSONField(default=dict, blank=True)
    idempotency_key = models.CharField("chiave di idempotenza", max_length=255, unique=True)
    state = models.CharField(max_length=20, choices=State.choices, default=State.QUEUED)
    priority = models.PositiveSmallIntegerField(default=5, help_text="1 = più urgente")
    run_after = models.DateTimeField("eseguire dopo")
    locked_by = models.CharField(max_length=120, blank=True)
    locked_until = models.DateTimeField("scadenza prenotazione", null=True, blank=True)
    attempts = models.PositiveSmallIntegerField("tentativi", default=0)
    max_attempts = models.PositiveSmallIntegerField(default=5)
    last_error = models.TextField(blank=True)
    result = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "attività"
        verbose_name_plural = "attività"
        indexes = [
            models.Index(fields=["state", "run_after", "priority"]),
            models.Index(fields=["state", "locked_until"]),
            models.Index(fields=["kind", "state"]),
        ]

    def __str__(self) -> str:
        return f"{self.kind} [{self.state}] {self.idempotency_key}"


class Heartbeat(models.Model):
    """Ultimo segnale di vita di scheduler e worker, per lo stato di salute."""

    name = models.CharField(max_length=120, unique=True)
    role = models.CharField(max_length=20)  # scheduler | worker
    last_seen = models.DateTimeField()
    detail = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = "segnale di vita"
        verbose_name_plural = "segnali di vita"

    def __str__(self) -> str:
        return f"{self.role}:{self.name}"
