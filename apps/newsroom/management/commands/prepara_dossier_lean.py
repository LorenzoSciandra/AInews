"""Prepara il primo dossier per domanda, «Quante prove sono state verificate con Lean?», come BOZZA.

Usa solo la revisione pubblicata della storia Cogentic (r1, pk 48 nel database locale) e le sue affermazioni.
Non pubblica nulla e non tocca la bozza aperta della storia: l'approvazione resta del curatore, in Redazione →
Domande. Rieseguirlo non duplica nulla.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.library.models import LearningPath
from apps.newsroom.models import Question, QuestionEvidence, QuestionVersion, Revision, Topic

SLUG = "quante-prove-verificate-con-lean"
STORY_SLUG = "mathematical-proof-discovery-with-gemini-e25e4a"

ANSWER = (
    "Non lo sappiamo. Google attribuisce al sistema Cogentic nuove dimostrazioni per otto problemi e indica due "
    "metodi di verifica, esperti o Lean 4, senza dire quale sia stato usato per ciascun risultato. Il numero di "
    "prove controllate in Lean resta sconosciuto: non è zero, è un dato che manca."
)
DOUBT = "Quali degli otto risultati hanno una prova controllata per intero in Lean 4 e quali soltanto la lettura di esperti."
NOW = (
    "Otto risultati annunciati dal produttore, con due metodi di verifica dichiarati: esperti oppure Lean 4. Per un "
    "solo caso, il P6 della congettura di Erdős–Hajnal, il post nomina gli esperti che l'hanno verificato. Nessuna "
    "revisione su rivista è indicata."
)
NEXT = "Cercare un elenco per problema, o i file Lean, pubblicati da Google o dagli autori; ricontrollare il post."
CLAIM_STARTS = [
    ("Secondo il post, i risultati sono verificati da esperti", "prova"),
    ("Il caso P6 della congettura di Erdős–Hajnal", "prova"),
    ("Il post non menziona pubblicazioni su rivista", "limite"),
]


class Command(BaseCommand):
    help = "Prepara come bozza il dossier «Quante prove sono state verificate con Lean?» dalla revisione pubblicata."

    @transaction.atomic
    def handle(self, *args, **opts):
        rev = (
            Revision.objects.filter(story__slug=STORY_SLUG, state="pubblicata")
            .select_related("story")
            .first()
        )
        if rev is None:
            raise CommandError("La storia Cogentic non ha una revisione pubblicata in questo database.")
        q, created = Question.objects.get_or_create(
            slug=SLUG,
            defaults={
                "question": "Quante prove sono state verificate con Lean?",
                "learn_label": "Come funziona una verifica formale?",
                "learning_path": LearningPath.objects.filter(slug="primi-passi-con-lean").first(),
            },
        )
        q.stories.add(rev.story)
        topic = Topic.objects.filter(slug="matematica").first()
        if topic:
            q.topics.add(topic)
        if q.versions.exists():
            self.stdout.write(f"Il dossier ha già {q.versions.count()} versioni: non tocco nulla.")
            return
        v = QuestionVersion.objects.create(
            question=q,
            number=1,
            answer=ANSWER,
            main_doubt=DOUBT,
            now_known=NOW,
            trigger_revision=rev,
            verified_on=rev.published_at.date(),
            next_check=NEXT,
        )
        for order, (start, role) in enumerate(CLAIM_STARTS):
            claim = rev.claims.filter(text__startswith=start).first()
            if claim is None:
                raise CommandError(f"Affermazione non trovata nella r{rev.number}: «{start}…»")
            QuestionEvidence.objects.create(version=v, claim=claim, role=role, order=order)
        self.stdout.write(
            f"Bozza v1 del dossier «{q.question}» pronta (domanda {q.pk}). Non è pubblica: si approva in Redazione → Domande."
        )
