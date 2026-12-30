"""Ripulisce i DOI salvati con la query dell'editore in coda (es. «?referrer=…»): il DOI finisce prima di «?»."""

import re
from urllib.parse import unquote

from django.db import migrations

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\"<>?#&]+[^\s\"<>?#&.,;)\]])", re.I)


def clean(apps, schema_editor):
    Document = apps.get_model("sources", "Document")
    for doc in Document.objects.filter(identifiers__has_key="doi"):
        raw = doc.identifiers.get("doi") or ""
        m = DOI_RE.search(unquote(raw))
        fixed = m.group(1).lower() if m else ""
        if fixed and fixed != raw:
            doc.identifiers = {**doc.identifiers, "doi": fixed, "doi_originale": raw}
            doc.save(update_fields=["identifiers"])


class Migration(migrations.Migration):
    dependencies = [("sources", "0005_segnali_validi")]
    operations = [migrations.RunPython(clean, migrations.RunPython.noop)]
