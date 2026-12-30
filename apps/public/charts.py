"""Registro delle grafiche: dati versionati in static/data, template con alternativa testuale."""

import json
from functools import cache
from pathlib import Path

from django.conf import settings

DATA_DIR = Path(settings.BASE_DIR) / "static" / "data"


@cache
def _load(name: str) -> dict:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


class _Charts(dict):
    def get(self, key, default=None):
        spec = super().get(key)
        if not spec:
            return default
        return {**spec, "data": _load(spec["file"])}


CHARTS = _Charts(
    {
        "alphaproof-imo2024": {
            "template": "charts/alphaproof.html",
            "file": "alphaproof-imo2024.json",
            "label": "IMO 2024: sei problemi, chi li ha risolti e come",
        },
        "passk-confronto": {
            "template": "charts/passk.html",
            "file": "passk-esempio-sintetico.json",
            "label": "Due protocolli a confronto: pass@1 e pass@5",
        },
    }
)
