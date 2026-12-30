"""Il traduttore locale aggiunge testi: non deve mai togliere quelli già tradotti."""

import importlib.util
import json
import sys
from types import SimpleNamespace

from django.conf import settings


def load(monkeypatch):
    fake = SimpleNamespace(
        Translator=lambda *a, **k: SimpleNamespace(translate_batch=lambda tokens, **k: []),
        SentencePieceProcessor=lambda **k: None,
    )
    monkeypatch.setitem(sys.modules, "ctranslate2", fake)
    monkeypatch.setitem(sys.modules, "sentencepiece", fake)
    spec = importlib.util.spec_from_file_location("traduci", settings.BASE_DIR / "scripts/traduci.py")
    traduci = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(traduci)
    return traduci


def test_il_traduttore_non_traduce_i_titoli_originali(monkeypatch):
    """Due articoli di arXiv erano usciti con il titolo in tedesco, francese e spagnolo, spacciato per originale."""
    traduci = load(monkeypatch)
    title = "Financial Time-Series Generation: A Systematic Survey of Taxonomy, Evaluation, Datasets, and Open Challenges"
    for key in (f"Titolo originale «{title}».", f"Preprint su arXiv · {title}"):
        assert traduci.titles(key) == [title]
        hidden = traduci.hide(key, [title])
        assert title not in hidden and traduci.show(hidden, [title]) == key
    # Le frasi italiane tra virgolette si traducono.
    assert (
        traduci.titles(
            "Quando una storia dice «dimostrato in Lean», controlla. Fonte · Che cosa dice la prova"
        )
        == []
    )


def test_il_traduttore_non_salva_testi_infedeli(monkeypatch):
    traduci = load(monkeypatch)
    assert traduci.faithful("Preprint su arXiv del 2026", "Preprint auf arXiv von 2026")
    assert not traduci.faithful("Preprint su arXiv del 2026", "Vordruck von 2026")
    assert not traduci.faithful("Preprint su arXiv del 2026", "Preprint auf arXiv von 2025")
    assert not traduci.faithful("Gemini risponde", "Gémeaux répond")


def test_il_traduttore_non_cancella_i_testi_delle_bozze(tmp_path, monkeypatch):
    traduci = load(monkeypatch)
    work, dest = tmp_path / "work", tmp_path / "locales"
    (work / "it-en").mkdir(parents=True)
    dest.mkdir()
    (work / "it-en/metadata.json").write_text(json.dumps({"from_code": "it", "to_code": "en"}))
    (work / "it.json").write_text(json.dumps(["Pubblico"]))
    before = {"Pubblico": "Public", "Testo di una bozza": "Draft text, by hand"}
    (dest / "en.json").write_text(json.dumps(before))
    monkeypatch.setattr(traduci, "WORK", work)
    monkeypatch.setattr(traduci, "DEST", dest)
    traduci.translate("en")
    assert json.loads((dest / "en.json").read_text()) == before
