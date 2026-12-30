"""Ortografia: una parola inventata dal modello non deve arrivare in pagina.

Usa Hunspell e il dizionario libero di LibreItalia, installati insieme al modello. Si guardano solo le parole
minuscole: nomi e sigle li controlla già il Critico sulla fonte. I termini presenti nella fonte sono ammessi.
"""

from __future__ import annotations

import re
import subprocess

from django.conf import settings

# Parole ormai comuni che il dizionario non conosce.
KNOWN = set(
    "baseline repository repo chatbot benchmark benchmarking online offline software hardware token prompt dataset smartphone app web feed blog "
    "post computer download upload podcast server cloud robot startup email newsletter deepfake open source machine "
    "learning deep training test trial feedback browser video audio multimodale multimodali multilingue preprint "
    "riaddestrare riaddestramento addestrabile sottogruppi sottoinsieme biomarcatori proteomica genomica crittografia "
    "disinformazione tokenizzazione iperparametri embedding streaming social".split()
)
WORD = re.compile(r"[a-zà-ÿ]+")
ELISION = re.compile(r"\b\w+['’](?=\w)")
_checked: dict[str, bool] = {}


def _paths():
    root = settings.AINEWS["AGENTS"]["model"].parent
    return root / "env/bin/hunspell", root / "dizionario"


def ready() -> bool:
    program, folder = _paths()
    return program.exists() and (folder / "it_IT.dic").exists()


def _ask(words: list[str]) -> None:
    program, folder = _paths()
    res = subprocess.run(
        [str(program), "-d", "it_IT", "-i", "UTF-8", "-l"],
        input="\n".join(words) + "\n",
        capture_output=True,
        text=True,
        timeout=20,
        env={"DICPATH": str(folder), "LC_ALL": "C.UTF-8"},
        check=False,
    )
    if res.returncode:
        return
    wrong = set(res.stdout.split())
    for w in words:
        _checked[w] = w not in wrong


def _shape(word: str) -> str:
    """Forma comune di un termine scientifico: «ophthalmologists» e «oftalmologi» hanno la stessa radice."""
    word = word.replace("ph", "f").replace("th", "t").replace("y", "i").replace("ct", "tt").replace("x", "s")
    return re.sub(r"(.)\1", r"\1", word)


def misspelled(text: str, source: str = "") -> list[str]:
    """Parole italiane inesistenti. Lista vuota anche quando il correttore non è installato."""
    if not ready():
        return []
    clean = re.sub(r"«[^»]*»|https?://\S+", " ", ELISION.sub(" ", text or ""))
    # Le parole con maiuscola, cifre o trattino sono nomi, sigle o modelli.
    tokens = [t.strip(".,;:!?()[]\"“”'’…") for t in clean.split()]
    words = list(dict.fromkeys(t for t in tokens if len(t) > 3 and WORD.fullmatch(t)))
    unknown = [w for w in words if w not in _checked]
    if unknown:
        try:
            _ask(unknown)
        except (OSError, subprocess.TimeoutExpired):
            return []
    wrong = [w for w in words if not _checked.get(w, True) and w not in KNOWN]
    if not wrong:
        return []
    original = set(WORD.findall(source.lower()))
    roots = {_shape(w)[:6] for w in original if len(w) > 6}
    return [w for w in wrong if w not in original and not (len(w) > 6 and _shape(w)[:6] in roots)]
