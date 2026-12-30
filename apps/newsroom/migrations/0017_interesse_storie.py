from django.db import migrations


def calcola_interesse(apps, schema_editor):
    """Le storie già raccolte ricevono lo stesso criterio di quelle nuove."""
    from apps.newsroom.interest import reader_interest

    Story = apps.get_model("newsroom", "Story")
    StoryDocument = apps.get_model("newsroom", "StoryDocument")
    for story in Story.objects.all():
        links = StoryDocument.objects.filter(story=story).select_related(
            "document__source", "document__current_version"
        )
        link = (
            links.filter(role="originale").order_by("added_at").first() or links.order_by("added_at").first()
        )
        doc = link.document if link else None
        version = doc.current_version if doc else None
        value, why = reader_interest(
            doc.kind if doc else "post",
            version.title if version else story.working_title,
            version.summary if version else "",
            doc.source.role if doc else "",
        )
        Story.objects.filter(pk=story.pk).update(interest=value, interest_why=why[:300])


class Migration(migrations.Migration):
    dependencies = [("newsroom", "0016_redazione_automatica")]
    operations = [migrations.RunPython(calcola_interesse, migrations.RunPython.noop)]
