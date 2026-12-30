"""Generazione incrementale fuori dal processo HTTP. Nessuna chiamata a servizi esterni."""

import json
import re
import sys
from pathlib import Path

import ctranslate2
import sentencepiece

BASE = Path(__file__).resolve().parents[1]
WORK = BASE / ".runtime/translation"
DEST = BASE / "apps/public/locales"


def read(file, default):
    return json.loads(file.read_text()) if file.exists() else default


def numbers(text):
    return re.findall(r"\d+", text)


# Nomi propri che il traduttore ha già storpiato («Gémeaux» per Gemini): se ne manca uno il testo non si salva.
NAMES = re.compile(
    r"(?<!\w)(?:AlphaProof|AlphaGeometry|DeepMind|Google|Gemini|Cogentic|Lean|Nature|mathlib|Gowers|Myers|GitHub"
    r"|arXiv|PyTorch|Python|OpenAI|Substack|Nguyen|Jung|Zulip|Springer|ACL|TMLR|Nash|Erdős|Apache|pass@\d)(?!\w)"
)
SERVICE = set(
    "il lo la gli le di del della dei delle degli che è un una per con nel nella da dal su al alla".split()
)
# Parole che il modello sceglie male: «Vordruck» è un modulo da compilare, non un articolo non ancora revisionato.
GLOSSARY = {"de": {"Vordruck": "Preprint"}}
MARKS = ["Zyx", "Xqz", "Qzy"]


def titles(text):
    """Titoli originali in inglese, tra virgolette o dopo «·»: si citano come sono, non si traducono."""
    out = []
    for t in re.findall(r"«([^»]+)»", text) + text.split(" · ")[1:]:
        words = re.findall(r"[^\W\d_]+", t)
        capital = sum(w[0].isupper() for w in words)
        if len(words) >= 4 and capital * 2 > len(words) and not SERVICE & {w.lower() for w in words}:
            out.append(t)
    return list(dict.fromkeys(out))


def hide(text, kept):
    for mark, title in zip(MARKS, kept, strict=False):
        text = text.replace(title, mark)
    return text


def show(text, kept):
    for mark, title in zip(MARKS, kept, strict=False):
        text = text.replace(mark, title)
    return text


def faithful(key, text):
    """Numeri, nomi propri e titoli originali devono arrivare intatti."""
    return (
        bool(text)
        and numbers(key) == numbers(text)
        and set(NAMES.findall(key)) <= set(NAMES.findall(text))
        and all(t in text for t in titles(key))
        and not re.search(r"(\w{3,})\s+\1\s+\1", text)
    )


def translate(lang):
    if not re.fullmatch("[a-z]{2,3}", lang) or lang == "it":
        raise ValueError("Codice lingua non valido")
    source = "it" if lang == "en" else "en"
    path = next(
        p.parent
        for p in WORK.glob("*/metadata.json")
        if (read(p, {})["from_code"], read(p, {})["to_code"]) == (source, lang)
    )
    vocab = sentencepiece.SentencePieceProcessor(model_file=str(path / "sentencepiece.model"))
    model = ctranslate2.Translator(str(path / "model"), compute_type="int8", intra_threads=2)
    output = DEST / (lang + ".json")
    existing = read(output, {})
    pivot = read(DEST / "en.json", {}) if source == "en" else {}
    keys = read(WORK / "it.json", [])
    todo = [k for k in keys if k not in existing and (source == "it" or k in pivot)]
    for i in range(0, len(todo), 32):
        chunk = todo[i : i + 32]
        phrases = [re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ü])", hide(pivot.get(k, k), titles(k))) for k in chunk]
        tokens = [vocab.encode(s, out_type=str) for items in phrases for s in items]
        results = iter(
            model.translate_batch(
                tokens,
                beam_size=2,
                max_batch_size=16,
                max_input_length=0,
                max_decoding_length=512,
                no_repeat_ngram_size=6,
            )
        )
        for k, items in zip(chunk, phrases, strict=True):
            text = " ".join(
                vocab.decode(next(results).hypotheses[0]).replace("▁", " ").strip() for _ in items
            )
            text = show(text, titles(k))
            for wrong, right in GLOSSARY.get(lang, {}).items():
                text = text.replace(wrong, right)
            if faithful(k, text):
                existing[k] = text
            else:
                print(lang, "da rivedere", k[:50], flush=True)
    tmp = output.with_suffix(".tmp")
    # Si aggiunge e non si toglie mai: i testi di una bozza non sono ancora pubblici, ma possono già
    # avere una traduzione scritta a mano.
    tmp.write_text(json.dumps(existing, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    tmp.replace(output)
    print(lang, len(existing), flush=True)


if __name__ == "__main__":
    for code in sys.argv[1:] or ["en", "de", "es", "fr"]:
        translate(code)
