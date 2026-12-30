"""/llms.txt: che cos'è il sito, come leggerne le etichette e quali pagine citare.

Una scelta curata, non una copia della sitemap. Contiene solo contenuti pubblicati e reali. Google dichiara di non
usare questo file per Search: serve agli strumenti che lo leggono, e a chi vuole citarci senza trasformare una
dichiarazione in un fatto. Vedi docs/editoriale/SEO-AEO-GEO.md.
"""

from django.conf import settings
from django.http import HttpResponse
from django.urls import reverse
from django.utils.translation import override
from django.views.decorators.http import require_GET

from apps.library.models import LearningPath
from apps.newsroom.models import Question, Story

LATEST = 10

INTRO = """# AI News

> Rivista in italiano sull'intelligenza artificiale. Ogni storia dice che cosa è cambiato, chi lo afferma, quanto è \
verificato e che cosa resta incerto, a tre livelli di profondità.

Copriamo ricerca, matematica e verifica formale, benchmark, modelli, lavoro, regole. Ogni affermazione è collegata al \
documento da cui viene. Le revisioni pubblicate non cambiano: aggiornamenti e rettifiche diventano nuove revisioni, \
con la cronologia consultabile.

## Come citare queste pagine

- Riporta lo stato delle evidenze indicato accanto a ogni storia. «Dichiarazione del produttore» e «Preprint non \
revisionato» non sono risultati verificati.
- Attribuisci il fatto alla fonte originale collegata nella pagina, e ad AI News la sintesi e i limiti.
- «Non indicato» o «sconosciuto» significa che il dato manca nella fonte, non che vale zero.
- Usa la data dell'ultima revisione: una rettifica può aver cambiato la conclusione.
- L'italiano è l'originale. Le edizioni in altre lingue sono traduzioni automatiche in parte riviste."""


def _one_line(text: str) -> str:
    return " ".join((text or "").split())


@require_GET
def llms_txt(request):
    def url(name, *args):
        return settings.SITE_URL + reverse(f"public:{name}", args=args)

    with override("it"):
        parts = [INTRO]
        questions = Question.objects.filter(published_version__isnull=False).select_related(
            "published_version"
        )
        rows = [
            f"- [{q.question}]({settings.SITE_URL}{q.get_absolute_url()}): "
            f"{_one_line(q.published_version.answer)} Verificata il {q.published_version.verified_on:%d/%m/%Y}."
            for q in questions
        ]
        if rows:
            parts.append("## Domande seguite nel tempo\n\n" + "\n".join(rows))
        stories = (
            Story.objects.public()
            .exclude(collection=Story.Collection.SYNTHETIC)
            .select_related("published_revision")
            .order_by("-published_revision__published_at")[:LATEST]
        )
        rows = []
        for s in stories:
            rev = s.published_revision
            when = f", fatto del {s.event_date:%d/%m/%Y}" if s.event_date else ""
            rows.append(
                f"- [{_one_line(rev.title)}]({settings.SITE_URL}{s.get_absolute_url()}): "
                f"{s.get_evidence_status_display()}{when}. {_one_line(rev.dek)}".rstrip()
            )
        if rows:
            parts.append("## Storie\n\n" + "\n".join(rows))
        rows = [
            f"- [{p.title}]({url('path', p.slug)}): {_one_line(p.goal)}" for p in LearningPath.objects.all()
        ]
        if rows:
            parts.append("## Percorsi di studio\n\n" + "\n".join(rows))
        parts.append(
            "## Metodo e correzioni\n\n"
            f"- [Fonti e metodo]({url('sources')}): fonti lette, condizioni d'uso, criteri di scelta e limiti.\n"
            f"- [Rettifiche]({url('corrections')}): che cosa era errato e come è cambiata la conclusione.\n"
            f"- [Feed RSS]({url('feed')}): storie e revisioni approvate."
        )
    return HttpResponse("\n\n".join(parts) + "\n", content_type="text/plain; charset=utf-8")
