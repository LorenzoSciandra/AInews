"""Politica di selezione iniziale (sezione 5 della specifica).

Ogni dimensione vale da 0 a 4 con una giustificazione. Il totale è
(30·N + 30·S + 25·I + 15·U) / 4, quindi fra 0 e 100. Il punteggio ordina la coda:
l'approvazione resta una decisione separata e umana.
"""

from decimal import ROUND_HALF_UP, Decimal

WEIGHTS = {"novelty": 30, "solidity": 30, "impact": 25, "utility": 15}
FEATURE_THRESHOLD = Decimal("75")
THEMATIC_THRESHOLD = Decimal("50")


def compute_total(n: int, s: int, i: int, u: int) -> Decimal:
    for name, v in (("novità", n), ("solidità", s), ("impatto", i), ("utilità", u)):
        if not 0 <= int(v) <= 4:
            raise ValueError(f"{name} deve essere fra 0 e 4, non {v}")
    total = Decimal(30 * n + 30 * s + 25 * i + 15 * u) / Decimal(4)
    return total.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def band_for(total, solidity: int) -> str:
    """Restituisce la collocazione proposta. Solidità < 2 sospende, qualunque sia il totale."""
    total = Decimal(str(total))
    if solidity < 2:
        return "verifica"
    if total >= FEATURE_THRESHOLD:
        return "evidenza"
    if total >= THEMATIC_THRESHOLD:
        return "tematico"
    return "candidato"


BAND_LABELS = {
    "evidenza": "Proposta in evidenza (≥ 75)",
    "tematico": "Proposta per il flusso tematico (50–75)",
    "candidato": "Candidato (< 50)",
    "verifica": "Sospesa per verifica (solidità < 2)",
}
